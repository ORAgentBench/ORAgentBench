#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, load_data, periods, robust_terminal_capacity, validate_and_score


EPS = 1e-7


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    model = Model("petroleum_terminal_two_stage_dro_inventory")
    model.hideOutput()
    horizon = periods(data)
    scenarios = list(sorted(data["scenarios"]))
    terminals = list(sorted(data["terminals"]))
    depots = list(sorted(data["depots"]))
    stations = list(sorted(data["stations"]))
    products = list(sorted(data["products"]))

    inbound = {
        (period_id, terminal_id, depot_id, product_id): model.addVar(
            lb=0.0, name=f"inbound[{period_id},{terminal_id},{depot_id},{product_id}]"
        )
        for period_id in horizon
        for (terminal_id, depot_id, product_id) in data["terminal_lanes"]
    }
    delivery = {
        (scenario_id, period_id, depot_id, station_id, product_id): model.addVar(
            lb=0.0, name=f"delivery[{scenario_id},{period_id},{depot_id},{station_id},{product_id}]"
        )
        for scenario_id in scenarios
        for period_id in horizon
        for (depot_id, station_id, product_id) in data["station_lanes"]
    }
    active = {
        (scenario_id, period_id, depot_id, station_id): model.addVar(
            vtype="B", name=f"active[{scenario_id},{period_id},{depot_id},{station_id}]"
        )
        for scenario_id in scenarios
        for period_id in horizon
        for depot_id in depots
        for station_id in stations
    }
    emergency = {
        (scenario_id, period_id, station_id, product_id): model.addVar(
            lb=0.0, name=f"emergency[{scenario_id},{period_id},{station_id},{product_id}]"
        )
        for scenario_id in scenarios
        for period_id in horizon
        for (station_id, product_id), tank in data["station_tanks"].items()
        if float(tank["tank_capacity_kl"]) > EPS
    }
    depot_inv = {
        (scenario_id, period_id, depot_id, product_id): model.addVar(
            lb=0.0,
            ub=float(data["depots"][depot_id][f"cap_{product_id}"]),
            name=f"depot_inv[{scenario_id},{period_id},{depot_id},{product_id}]",
        )
        for scenario_id in scenarios
        for period_id in horizon
        for depot_id in depots
        for product_id in products
    }
    station_inv = {
        (scenario_id, period_id, station_id, product_id): model.addVar(
            lb=0.0,
            ub=float(data["station_tanks"][(station_id, product_id)]["tank_capacity_kl"]),
            name=f"station_inv[{scenario_id},{period_id},{station_id},{product_id}]",
        )
        for scenario_id in scenarios
        for period_id in horizon
        for (station_id, product_id), tank in data["station_tanks"].items()
        if float(tank["tank_capacity_kl"]) > EPS
    }
    shortage = {
        (scenario_id, period_id, station_id, product_id): model.addVar(
            lb=0.0, name=f"shortage[{scenario_id},{period_id},{station_id},{product_id}]"
        )
        for scenario_id in scenarios
        for period_id in horizon
        for (station_id, product_id), tank in data["station_tanks"].items()
        if float(tank["tank_capacity_kl"]) > EPS
    }
    scenario_cost = {sid: model.addVar(lb=0.0, name=f"scenario_cost[{sid}]") for sid in scenarios}
    worst_cost = model.addVar(lb=0.0, name="worst_scenario_cost")

    for period_id in horizon:
        for terminal_id in terminals:
            for product_id in products:
                model.addCons(
                    quicksum(
                        inbound[(period_id, terminal_id, depot_id, product_id)]
                        for depot_id in depots
                        if (period_id, terminal_id, depot_id, product_id) in inbound
                    )
                    <= robust_terminal_capacity(data, period_id, terminal_id, product_id),
                    name=f"terminal_cap[{period_id},{terminal_id},{product_id}]",
                )
        for key, minimum in data["terminal_commitments"].items():
            commit_period, terminal_id, depot_id, product_id = key
            if commit_period == period_id:
                model.addCons(
                    inbound[(period_id, terminal_id, depot_id, product_id)] >= minimum,
                    name=f"take_or_pay[{period_id},{terminal_id},{depot_id},{product_id}]",
                )
        for (terminal_id, depot_id, product_id), lane in data["terminal_lanes"].items():
            model.addCons(
                inbound[(period_id, terminal_id, depot_id, product_id)] <= float(lane["max_daily_kl"]),
                name=f"inbound_lane_cap[{period_id},{terminal_id},{depot_id},{product_id}]",
            )

    for scenario_id in scenarios:
        sc_cost_terms = []
        for period_index, period_id in enumerate(horizon):
            prev_period = horizon[period_index - 1] if period_index else None
            for depot_id in depots:
                fleet = data["depot_fleet"][(depot_id, period_id)]
                model.addCons(
                    quicksum(active[(scenario_id, period_id, depot_id, station_id)] for station_id in stations)
                    <= int(float(fleet["max_active_stops"])),
                    name=f"active_stop_cap[{scenario_id},{period_id},{depot_id}]",
                )
                model.addCons(
                    quicksum(
                        delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                        for station_id in stations
                        for product_id in products
                        if (scenario_id, period_id, depot_id, station_id, product_id) in delivery
                    )
                    <= float(fleet["max_outbound_kl"]),
                    name=f"outbound_cap[{scenario_id},{period_id},{depot_id}]",
                )
                for station_id in stations:
                    pair_qty = quicksum(
                        delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                        for product_id in products
                        if (scenario_id, period_id, depot_id, station_id, product_id) in delivery
                    )
                    model.addCons(
                        pair_qty <= float(data["config"]["max_kl_per_active_stop"]) * active[(scenario_id, period_id, depot_id, station_id)],
                        name=f"active_pair_volume[{scenario_id},{period_id},{depot_id},{station_id}]",
                    )
                    sc_cost_terms.append(float(data["config"]["active_stop_cost"]) * active[(scenario_id, period_id, depot_id, station_id)])
                for product_id in products:
                    model.addCons(
                        quicksum(
                            delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                            for station_id in stations
                            if (scenario_id, period_id, depot_id, station_id, product_id) in delivery
                        )
                        <= data["depot_product_shift_capacity"][(depot_id, period_id, product_id)],
                        name=f"product_shift_cap[{scenario_id},{period_id},{depot_id},{product_id}]",
                    )
                    inbound_qty = quicksum(
                        inbound[(period_id, terminal_id, depot_id, product_id)]
                        for terminal_id in terminals
                        if (period_id, terminal_id, depot_id, product_id) in inbound
                    )
                    outbound_qty = quicksum(
                        delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                        for station_id in stations
                        if (scenario_id, period_id, depot_id, station_id, product_id) in delivery
                    )
                    initial = float(data["depots"][depot_id][f"initial_{product_id}"])
                    previous = initial if prev_period is None else depot_inv[(scenario_id, prev_period, depot_id, product_id)]
                    model.addCons(
                        depot_inv[(scenario_id, period_id, depot_id, product_id)] == previous + inbound_qty - outbound_qty,
                        name=f"depot_balance[{scenario_id},{period_id},{depot_id},{product_id}]",
                    )
                    model.addCons(
                        depot_inv[(scenario_id, period_id, depot_id, product_id)]
                        >= float(data["depots"][depot_id][f"reserve_{product_id}"]),
                        name=f"depot_reserve[{scenario_id},{period_id},{depot_id},{product_id}]",
                    )
                    sc_cost_terms.append(
                        float(data["products"][product_id]["holding_cost_depot_per_kl_day"])
                        * depot_inv[(scenario_id, period_id, depot_id, product_id)]
                    )
            for (depot_id, station_id, product_id), lane in data["station_lanes"].items():
                impact = data["lane_impacts"][(scenario_id, period_id, depot_id, station_id, product_id)]
                var = delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                model.addCons(
                    var <= float(lane["max_daily_kl"]) * impact,
                    name=f"lane_impact_cap[{scenario_id},{period_id},{depot_id},{station_id},{product_id}]",
                )
                product = data["products"][product_id]
                sc_cost_terms.append(
                    (float(lane["cost_per_kl"]) + float(lane["carbon_kg_per_kl"]) * float(product["carbon_cost_per_kg"])) * var
                )
            for (station_id, product_id), tank in data["station_tanks"].items():
                if float(tank["tank_capacity_kl"]) <= EPS:
                    continue
                received = quicksum(
                    delivery[(scenario_id, period_id, depot_id, station_id, product_id)]
                    for depot_id in depots
                    if (scenario_id, period_id, depot_id, station_id, product_id) in delivery
                )
                em_qty = emergency[(scenario_id, period_id, station_id, product_id)]
                demand = data["demands"][(scenario_id, period_id, station_id, product_id)]
                previous = (
                    float(tank["initial_inventory_kl"])
                    if prev_period is None
                    else station_inv[(scenario_id, prev_period, station_id, product_id)]
                )
                model.addCons(
                    station_inv[(scenario_id, period_id, station_id, product_id)]
                    == previous + received + em_qty - demand + shortage[(scenario_id, period_id, station_id, product_id)],
                    name=f"station_balance[{scenario_id},{period_id},{station_id},{product_id}]",
                )
                model.addCons(
                    shortage[(scenario_id, period_id, station_id, product_id)]
                    <= (1.0 - float(tank["daily_service_floor"])) * demand,
                    name=f"service_floor[{scenario_id},{period_id},{station_id},{product_id}]",
                )
                model.addCons(
                    station_inv[(scenario_id, period_id, station_id, product_id)] >= float(tank["emergency_reserve_kl"]),
                    name=f"station_reserve[{scenario_id},{period_id},{station_id},{product_id}]",
                )
                product = data["products"][product_id]
                sc_cost_terms.append(float(product["emergency_cost_per_kl"]) * em_qty)
                sc_cost_terms.append(float(product["shortage_penalty_per_kl"]) * shortage[(scenario_id, period_id, station_id, product_id)])
                sc_cost_terms.append(
                    float(product["holding_cost_station_per_kl_day"]) * station_inv[(scenario_id, period_id, station_id, product_id)]
                )
        for product_id in products:
            model.addCons(
                quicksum(
                    emergency[(scenario_id, period_id, station_id, product_id)]
                    for period_id in horizon
                    for station_id in stations
                    if (scenario_id, period_id, station_id, product_id) in emergency
                )
                <= data["emergency_caps"][(scenario_id, product_id)],
                name=f"emergency_cap[{scenario_id},{product_id}]",
            )
        model.addCons(scenario_cost[scenario_id] == quicksum(sc_cost_terms), name=f"scenario_cost_def[{scenario_id}]")
        model.addCons(worst_cost >= scenario_cost[scenario_id], name=f"worst_cost[{scenario_id}]")

    regular_cost_terms = []
    for (period_id, terminal_id, depot_id, product_id), var in inbound.items():
        lane = data["terminal_lanes"][(terminal_id, depot_id, product_id)]
        product = data["products"][product_id]
        regular_cost_terms.append(
            (float(lane["cost_per_kl"]) + float(lane["carbon_kg_per_kl"]) * float(product["carbon_cost_per_kg"])) * var
        )
    epsilon = float(data["config"]["ambiguity_worst_case_weight"])
    model.setObjective(
        quicksum(regular_cost_terms)
        + (1.0 - epsilon)
        * quicksum(float(data["scenarios"][sid]["probability"]) * scenario_cost[sid] for sid in scenarios)
        + epsilon * worst_cost,
        "minimize",
    )
    return model


def sorted_terminal_options(data: dict[str, Any], depot_id: str, product_id: str) -> list[str]:
    options = []
    for terminal_id in data["terminals"]:
        lane = data["terminal_lanes"].get((terminal_id, depot_id, product_id))
        if lane:
            options.append((float(lane["cost_per_kl"]), terminal_id))
    return [terminal_id for _, terminal_id in sorted(options)]


def station_reserve(data: dict[str, Any], station_id: str, product_id: str) -> float:
    return float(data["station_tanks"][(station_id, product_id)]["emergency_reserve_kl"])


def station_capacity(data: dict[str, Any], station_id: str, product_id: str) -> float:
    return float(data["station_tanks"][(station_id, product_id)]["tank_capacity_kl"])


def estimate_depot_need(data: dict[str, Any], period_id: str, depot_id: str, product_id: str, mode: str) -> float:
    total = 0.0
    for station_id in data["stations"]:
        if (depot_id, station_id, product_id) not in data["station_lanes"]:
            continue
        best_depot = choose_depot_order(data, "SC01", period_id, station_id, product_id, mode)[0]
        if best_depot != depot_id:
            continue
        worst_demand = max(
            data["demands"].get((scenario_id, period_id, station_id, product_id), 0.0)
            for scenario_id in data["scenarios"]
        )
        total += worst_demand + 0.35 * station_reserve(data, station_id, product_id)
    return total


def choose_depot_order(
    data: dict[str, Any],
    scenario_id: str,
    period_id: str,
    station_id: str,
    product_id: str,
    mode: str,
    depot_inv: dict[tuple[str, str], float] | None = None,
) -> list[str]:
    ranked = []
    for depot_id in data["depots"]:
        lane = data["station_lanes"].get((depot_id, station_id, product_id))
        if not lane:
            continue
        impact = data["lane_impacts"][(scenario_id, period_id, depot_id, station_id, product_id)]
        cost = float(lane["cost_per_kl"])
        resilience = float(lane["max_daily_kl"]) * impact
        stock_bonus = 0.0
        if depot_inv is not None:
            stock_bonus = max(0.0, depot_inv[(depot_id, product_id)] - float(data["depots"][depot_id][f"reserve_{product_id}"]))
        if mode == "resilience":
            score = cost - 0.42 * resilience
        elif mode == "stock":
            score = cost - 0.18 * stock_bonus
        elif mode == "critical_south":
            score = cost - (8.0 if depot_id in {"D_SOUTH", "D_METRO"} else 0.0)
        else:
            score = cost
        ranked.append((score, depot_id))
    return [depot_id for _, depot_id in sorted(ranked)]


def allocate_inbound(
    data: dict[str, Any],
    period_id: str,
    product_id: str,
    depot_id: str,
    qty_needed: float,
    depot_room: float,
    inbound: dict[tuple[str, str, str, str], float],
    terminal_remaining: dict[tuple[str, str], float],
    lane_remaining: dict[tuple[str, str, str], float],
) -> float:
    qty_needed = max(0.0, min(qty_needed, depot_room))
    loaded = 0.0
    for terminal_id in sorted_terminal_options(data, depot_id, product_id):
        if qty_needed <= EPS:
            break
        key_tp = (terminal_id, product_id)
        key_lane = (terminal_id, depot_id, product_id)
        take = min(qty_needed, terminal_remaining[key_tp], lane_remaining[key_lane])
        if take <= EPS:
            continue
        inbound[(period_id, terminal_id, depot_id, product_id)] = inbound.get((period_id, terminal_id, depot_id, product_id), 0.0) + take
        terminal_remaining[key_tp] -= take
        lane_remaining[key_lane] -= take
        qty_needed -= take
        loaded += take
    return loaded


def apply_commitments(
    data: dict[str, Any],
    period_id: str,
    inbound: dict[tuple[str, str, str, str], float],
    terminal_remaining: dict[tuple[str, str], float],
    lane_remaining: dict[tuple[str, str, str], float],
    scenario_depot_inv: dict[str, dict[tuple[str, str], float]],
) -> None:
    for (commit_period, terminal_id, depot_id, product_id), minimum in data["terminal_commitments"].items():
        if commit_period != period_id:
            continue
        current = inbound.get((period_id, terminal_id, depot_id, product_id), 0.0)
        need = max(0.0, minimum - current)
        if need <= EPS:
            continue
        key_tp = (terminal_id, product_id)
        key_lane = (terminal_id, depot_id, product_id)
        depot_room = min(
            float(data["depots"][depot_id][f"cap_{product_id}"]) - scenario_depot_inv[scenario_id][(depot_id, product_id)]
            for scenario_id in data["scenarios"]
        )
        take = min(need, terminal_remaining[key_tp], lane_remaining[key_lane], depot_room)
        if take + 1e-5 < need:
            raise RuntimeError(
                f"Commitment cannot be loaded: {period_id} {terminal_id}->{depot_id} {product_id} need {need}, available {take}"
            )
        inbound[(period_id, terminal_id, depot_id, product_id)] = current + take
        terminal_remaining[key_tp] -= take
        lane_remaining[key_lane] -= take
        for scenario_id in data["scenarios"]:
                scenario_depot_inv[scenario_id][(depot_id, product_id)] += take


def replay_candidate_values(data: dict[str, Any], candidate: dict[str, Any]) -> dict[str, float]:
    values: dict[str, float] = {}
    scenario_costs: dict[str, float] = {}
    horizon = periods(data)

    for (period_id, terminal_id, depot_id, product_id), qty in candidate["inbound"].items():
        values[f"inbound[{period_id},{terminal_id},{depot_id},{product_id}]"] = qty

    for scenario_id in data["scenarios"]:
        depot_inv = {
            (depot_id, product_id): float(row[f"initial_{product_id}"])
            for depot_id, row in data["depots"].items()
            for product_id in data["products"]
        }
        station_inv = {
            (station_id, product_id): float(tank["initial_inventory_kl"])
            for (station_id, product_id), tank in data["station_tanks"].items()
            if float(tank["tank_capacity_kl"]) > EPS
        }
        scenario_cost = 0.0

        for period_id in horizon:
            for depot_id in data["depots"]:
                for station_id in data["stations"]:
                    pair_qty = sum(
                        candidate["delivery"].get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        for product_id in data["products"]
                    )
                    values[f"active[{scenario_id},{period_id},{depot_id},{station_id}]"] = 1.0 if pair_qty > EPS else 0.0
                    if pair_qty > EPS:
                        scenario_cost += float(data["config"]["active_stop_cost"])

                for product_id in data["products"]:
                    inbound_qty = sum(
                        candidate["inbound"].get((period_id, terminal_id, depot_id, product_id), 0.0)
                        for terminal_id in data["terminals"]
                    )
                    outbound_qty = 0.0
                    for station_id in data["stations"]:
                        qty = candidate["delivery"].get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        if qty <= EPS:
                            continue
                        values[f"delivery[{scenario_id},{period_id},{depot_id},{station_id},{product_id}]"] = qty
                        lane = data["station_lanes"][(depot_id, station_id, product_id)]
                        product = data["products"][product_id]
                        scenario_cost += qty * (
                            float(lane["cost_per_kl"])
                            + float(lane["carbon_kg_per_kl"]) * float(product["carbon_cost_per_kg"])
                        )
                        outbound_qty += qty
                    depot_inv[(depot_id, product_id)] += inbound_qty - outbound_qty
                    values[f"depot_inv[{scenario_id},{period_id},{depot_id},{product_id}]"] = depot_inv[(depot_id, product_id)]
                    scenario_cost += max(0.0, depot_inv[(depot_id, product_id)]) * float(
                        data["products"][product_id]["holding_cost_depot_per_kl_day"]
                    )

            for (station_id, product_id), tank in data["station_tanks"].items():
                if float(tank["tank_capacity_kl"]) <= EPS:
                    continue
                received = sum(
                    candidate["delivery"].get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                    for depot_id in data["depots"]
                )
                em_qty = candidate["emergency"].get((scenario_id, period_id, station_id, product_id), 0.0)
                if em_qty > EPS:
                    values[f"emergency[{scenario_id},{period_id},{station_id},{product_id}]"] = em_qty
                demand = data["demands"][(scenario_id, period_id, station_id, product_id)]
                available = station_inv[(station_id, product_id)] + received + em_qty
                shortage = max(0.0, demand - available)
                ending = max(0.0, available - demand)
                values[f"shortage[{scenario_id},{period_id},{station_id},{product_id}]"] = shortage
                values[f"station_inv[{scenario_id},{period_id},{station_id},{product_id}]"] = ending
                station_inv[(station_id, product_id)] = ending
                product = data["products"][product_id]
                scenario_cost += em_qty * float(product["emergency_cost_per_kl"])
                scenario_cost += shortage * float(product["shortage_penalty_per_kl"])
                scenario_cost += ending * float(product["holding_cost_station_per_kl_day"])

        values[f"scenario_cost[{scenario_id}]"] = scenario_cost
        scenario_costs[scenario_id] = scenario_cost

    if scenario_costs:
        values["worst_scenario_cost"] = max(scenario_costs.values())
    return values


def add_warm_start(model: Model, data: dict[str, Any], candidate: dict[str, Any]) -> bool:
    values = replay_candidate_values(data, candidate)
    sol = model.createSol()
    for var in model.getVars():
        model.setSolVal(sol, var, values.get(var.name, 0.0))
    try:
        return bool(model.addSol(sol, free=True))
    except Exception:
        return False


def model_candidate(env_dir: Path, time_limit: float, warm_start: dict[str, Any] | None = None) -> dict[str, Any] | None:
    data = load_data(env_dir)
    model = build_model(env_dir)
    model.setParam("limits/time", min(max(time_limit * 0.2, 8.0), 40.0))
    model.setParam("limits/gap", 0.03)
    if warm_start is not None:
        add_warm_start(model, data, warm_start)
    model.optimize()
    if model.getNSols() == 0:
        return None
    candidate = {"inbound": {}, "delivery": {}, "emergency": {}}
    for var in model.getVars():
        value = model.getVal(var)
        if value <= 1e-5:
            continue
        name = var.name
        if name.startswith("inbound["):
            period_id, terminal_id, depot_id, product_id = name[len("inbound[") : -1].split(",", 3)
            candidate["inbound"][(period_id, terminal_id, depot_id, product_id)] = value
        elif name.startswith("delivery["):
            scenario_id, period_id, depot_id, station_id, product_id = name[len("delivery[") : -1].split(",", 4)
            candidate["delivery"][(scenario_id, period_id, depot_id, station_id, product_id)] = value
        elif name.startswith("emergency["):
            scenario_id, period_id, station_id, product_id = name[len("emergency[") : -1].split(",", 3)
            candidate["emergency"][(scenario_id, period_id, station_id, product_id)] = value
    return candidate


def try_candidate(data: dict[str, Any], buffer_scale: float, mode: str, emergency_bias: float) -> dict[str, Any]:
    inbound: dict[tuple[str, str, str, str], float] = {}
    delivery: dict[tuple[str, str, str, str, str], float] = {}
    emergency: dict[tuple[str, str, str, str], float] = {}
    scenario_depot_inv = {
        scenario_id: {
            (depot_id, product_id): float(row[f"initial_{product_id}"])
            for depot_id, row in data["depots"].items()
            for product_id in data["products"]
        }
        for scenario_id in data["scenarios"]
    }
    scenario_station_inv = {
        scenario_id: {
            (station_id, product_id): float(tank["initial_inventory_kl"])
            for (station_id, product_id), tank in data["station_tanks"].items()
            if float(tank["tank_capacity_kl"]) > EPS
        }
        for scenario_id in data["scenarios"]
    }
    emergency_remaining = {
        (scenario_id, product_id): data["emergency_caps"][(scenario_id, product_id)]
        for scenario_id in data["scenarios"]
        for product_id in data["products"]
    }

    for period_id in periods(data):
        terminal_remaining = {
            (terminal_id, product_id): robust_terminal_capacity(data, period_id, terminal_id, product_id)
            for terminal_id in data["terminals"]
            for product_id in data["products"]
        }
        lane_remaining = {
            (terminal_id, depot_id, product_id): float(lane["max_daily_kl"])
            for (terminal_id, depot_id, product_id), lane in data["terminal_lanes"].items()
        }
        apply_commitments(data, period_id, inbound, terminal_remaining, lane_remaining, scenario_depot_inv)

        for product_id in data["products"]:
            depots_by_low_stock = sorted(
                data["depots"],
                key=lambda did: min(scenario_depot_inv[sid][(did, product_id)] for sid in data["scenarios"]),
            )
            for depot_id in depots_by_low_stock:
                min_stock = min(scenario_depot_inv[sid][(depot_id, product_id)] for sid in data["scenarios"])
                max_stock = max(scenario_depot_inv[sid][(depot_id, product_id)] for sid in data["scenarios"])
                reserve = float(data["depots"][depot_id][f"reserve_{product_id}"])
                cap = float(data["depots"][depot_id][f"cap_{product_id}"])
                target = reserve + buffer_scale * estimate_depot_need(data, period_id, depot_id, product_id, mode)
                target = min(cap * 0.92, max(target, reserve + 12.0))
                need = max(0.0, target - min_stock)
                room = max(0.0, cap - max_stock)
                loaded = allocate_inbound(data, period_id, product_id, depot_id, need, room, inbound, terminal_remaining, lane_remaining)
                if loaded > EPS:
                    for scenario_id in data["scenarios"]:
                        scenario_depot_inv[scenario_id][(depot_id, product_id)] += loaded

        for scenario_id in data["scenarios"]:
            fleet_remaining = {
                depot_id: float(data["depot_fleet"][(depot_id, period_id)]["max_outbound_kl"])
                for depot_id in data["depots"]
            }
            shift_remaining = {
                (depot_id, product_id): data["depot_product_shift_capacity"][(depot_id, period_id, product_id)]
                for depot_id in data["depots"]
                for product_id in data["products"]
            }
            stop_remaining = {
                depot_id: int(float(data["depot_fleet"][(depot_id, period_id)]["max_active_stops"]))
                for depot_id in data["depots"]
            }
            pair_remaining: dict[tuple[str, str], float] = {}
            lane_remaining_ds = {
                (depot_id, station_id, product_id): float(lane["max_daily_kl"])
                * data["lane_impacts"][(scenario_id, period_id, depot_id, station_id, product_id)]
                for (depot_id, station_id, product_id), lane in data["station_lanes"].items()
            }
            station_product_order = sorted(
                [
                    (data["stations"][station_id]["priority_class"] != "critical", station_id, product_id)
                    for (station_id, product_id), tank in data["station_tanks"].items()
                    if float(tank["tank_capacity_kl"]) > EPS
                ]
            )
            for _, station_id, product_id in station_product_order:
                demand = data["demands"][(scenario_id, period_id, station_id, product_id)]
                current = scenario_station_inv[scenario_id][(station_id, product_id)]
                reserve = station_reserve(data, station_id, product_id)
                target_receipt = max(0.0, demand + reserve - current)
                tank_room = max(0.0, station_capacity(data, station_id, product_id) - current)
                target_receipt = min(target_receipt, tank_room + demand)
                needed = target_receipt
                for depot_id in choose_depot_order(
                    data,
                    scenario_id,
                    period_id,
                    station_id,
                    product_id,
                    mode,
                    scenario_depot_inv[scenario_id],
                ):
                    if needed <= EPS:
                        break
                    depot_reserve = float(data["depots"][depot_id][f"reserve_{product_id}"])
                    available = max(0.0, scenario_depot_inv[scenario_id][(depot_id, product_id)] - depot_reserve)
                    if available <= EPS:
                        continue
                    pair = (depot_id, station_id)
                    if pair not in pair_remaining:
                        if stop_remaining[depot_id] <= 0:
                            continue
                        pair_remaining[pair] = float(data["config"]["max_kl_per_active_stop"])
                        stop_remaining[depot_id] -= 1
                    cap = min(
                        needed,
                        available,
                        fleet_remaining[depot_id],
                        shift_remaining[(depot_id, product_id)],
                        pair_remaining[pair],
                        lane_remaining_ds.get((depot_id, station_id, product_id), 0.0),
                    )
                    if cap <= EPS:
                        continue
                    delivery[(scenario_id, period_id, depot_id, station_id, product_id)] = (
                        delivery.get((scenario_id, period_id, depot_id, station_id, product_id), 0.0) + cap
                    )
                    scenario_depot_inv[scenario_id][(depot_id, product_id)] -= cap
                    fleet_remaining[depot_id] -= cap
                    shift_remaining[(depot_id, product_id)] -= cap
                    pair_remaining[pair] -= cap
                    lane_remaining_ds[(depot_id, station_id, product_id)] -= cap
                    needed -= cap

                if needed > EPS:
                    use_emergency = min(needed, emergency_remaining[(scenario_id, product_id)] * emergency_bias)
                    if use_emergency > EPS:
                        emergency[(scenario_id, period_id, station_id, product_id)] = (
                            emergency.get((scenario_id, period_id, station_id, product_id), 0.0) + use_emergency
                        )
                        emergency_remaining[(scenario_id, product_id)] -= use_emergency
                        needed -= use_emergency

                received = target_receipt - needed
                demand_served = min(demand, current + received)
                scenario_station_inv[scenario_id][(station_id, product_id)] = current + received - demand_served

    return {"inbound": inbound, "delivery": delivery, "emergency": emergency}


def write_solution(path: Path, candidate: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["row_type", "scenario_id", "period_id", "origin_id", "destination_id", "product_id", "quantity"],
        )
        writer.writeheader()
        for (period_id, terminal_id, depot_id, product_id), qty in sorted(candidate["inbound"].items()):
            if qty > 1e-6:
                writer.writerow(
                    {
                        "row_type": "inbound",
                        "scenario_id": "",
                        "period_id": period_id,
                        "origin_id": terminal_id,
                        "destination_id": depot_id,
                        "product_id": product_id,
                        "quantity": f"{qty:.6f}",
                    }
                )
        for (scenario_id, period_id, depot_id, station_id, product_id), qty in sorted(candidate["delivery"].items()):
            if qty > 1e-6:
                writer.writerow(
                    {
                        "row_type": "delivery",
                        "scenario_id": scenario_id,
                        "period_id": period_id,
                        "origin_id": depot_id,
                        "destination_id": station_id,
                        "product_id": product_id,
                        "quantity": f"{qty:.6f}",
                    }
                )
        for (scenario_id, period_id, station_id, product_id), qty in sorted(candidate["emergency"].items()):
            if qty > 1e-6:
                writer.writerow(
                    {
                        "row_type": "emergency",
                        "scenario_id": scenario_id,
                        "period_id": period_id,
                        "origin_id": "EMERGENCY",
                        "destination_id": station_id,
                        "product_id": product_id,
                        "quantity": f"{qty:.6f}",
                    }
                )


def trim_inbound_surplus(candidate: dict[str, Any], data: dict[str, Any], env_dir: Path, scratch: Path) -> dict[str, Any]:
    """Reduce non-committed inbound quantities while preserving evaluator feasibility."""
    trimmed = {
        "inbound": candidate["inbound"].copy(),
        "delivery": candidate["delivery"],
        "emergency": candidate["emergency"],
    }
    write_solution(scratch, trimmed)
    best_eval = validate_and_score(scratch, env_dir)
    if not best_eval.get("feasible"):
        return {"candidate": candidate, "evaluation": best_eval, "trim_trials": 0, "trimmed_lanes": 0}

    trim_trials = 0
    trimmed_lanes = 0
    for key in sorted(trimmed["inbound"], key=lambda item: trimmed["inbound"][item], reverse=True):
        current = trimmed["inbound"].get(key, 0.0)
        minimum = data["terminal_commitments"].get(key, 0.0)
        reducible = max(0.0, current - minimum)
        if reducible <= 1e-5:
            continue

        lo = 0.0
        hi = reducible
        best_remove = 0.0
        for _ in range(18):
            mid = (lo + hi) / 2.0
            trial = {
                "inbound": trimmed["inbound"].copy(),
                "delivery": trimmed["delivery"],
                "emergency": trimmed["emergency"],
            }
            trial["inbound"][key] = current - mid
            write_solution(scratch, trial)
            evaluation = validate_and_score(scratch, env_dir)
            trim_trials += 1
            if evaluation.get("feasible"):
                best_remove = mid
                lo = mid
            else:
                hi = mid

        if best_remove <= 1e-4:
            continue
        old_objective = float(best_eval["objective"])
        trimmed["inbound"][key] = current - best_remove
        write_solution(scratch, trimmed)
        evaluation = validate_and_score(scratch, env_dir)
        if evaluation.get("feasible") and float(evaluation["objective"]) < old_objective - 1e-7:
            best_eval = evaluation
            trimmed_lanes += 1
        else:
            trimmed["inbound"][key] = current
            write_solution(scratch, trimmed)
            best_eval = validate_and_score(scratch, env_dir)

    return {
        "candidate": trimmed,
        "evaluation": best_eval,
        "trim_trials": trim_trials,
        "trimmed_lanes": trimmed_lanes,
    }


def solve_heuristic(env_dir: Path, output: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    candidate_specs = [
        (buffer, mode, emergency_bias)
        for buffer in (0.62, 0.67, 0.674, 0.675, 0.68, 0.69, 0.70, 0.78, 0.85, 1.05, 1.25, 1.45, 1.65)
        for mode in ("cost", "resilience", "stock", "critical_south")
        for emergency_bias in (0.55, 0.8, 1.0)
    ]
    best_payload: dict[str, Any] | None = None
    best_candidate: dict[str, Any] | None = None
    infeasible_summaries: list[dict[str, Any]] = []
    scratch = output.with_suffix(".candidate.csv")
    for buffer, mode, emergency_bias in candidate_specs:
        candidate = try_candidate(deepcopy(data), buffer, mode, emergency_bias)
        write_solution(scratch, candidate)
        evaluation = validate_and_score(scratch, env_dir)
        payload = {
            "buffer_scale": buffer,
            "mode": mode,
            "emergency_bias": emergency_bias,
            "feasible": bool(evaluation.get("feasible")),
            "objective": evaluation.get("objective"),
            "error_count": evaluation.get("error_count", 0),
        }
        if not evaluation.get("feasible"):
            payload["first_errors"] = evaluation.get("errors", [])[:5]
            infeasible_summaries.append(payload)
            continue
        if best_payload is None or float(evaluation["objective"]) < float(best_payload["objective"]):
            best_payload = {
                **payload,
                "objective": float(evaluation["objective"]),
                "regular_cost": evaluation["regular_cost"],
                "expected_scenario_cost": evaluation["expected_scenario_cost"],
                "worst_scenario_cost": evaluation["worst_scenario_cost"],
            }
            best_candidate = candidate

    mip_payload = None
    if best_candidate is not None:
        mip_candidate = model_candidate(env_dir, 90.0, warm_start=best_candidate)
        if mip_candidate is not None:
            write_solution(scratch, mip_candidate)
            evaluation = validate_and_score(scratch, env_dir)
            if evaluation.get("feasible"):
                mip_payload = {
                    "buffer_scale": "warm_started_two_stage_mip",
                    "mode": "two_stage_dro",
                    "emergency_bias": "optimized",
                    "feasible": True,
                    "objective": float(evaluation["objective"]),
                    "regular_cost": evaluation["regular_cost"],
                    "expected_scenario_cost": evaluation["expected_scenario_cost"],
                    "worst_scenario_cost": evaluation["worst_scenario_cost"],
                }
                if best_payload is None or float(evaluation["objective"]) <= float(best_payload["objective"]) + 1e-7:
                    best_payload = mip_payload
                    best_candidate = mip_candidate
            else:
                infeasible_summaries.append(
                    {
                        "buffer_scale": "warm_started_two_stage_mip",
                        "mode": "two_stage_dro",
                        "emergency_bias": "optimized",
                        "feasible": False,
                        "error_count": evaluation.get("error_count", 0),
                        "first_errors": evaluation.get("errors", [])[:5],
                    }
                )

    if best_candidate is None or best_payload is None:
        raise RuntimeError(json.dumps({"message": "No heuristic candidate passed evaluation", "candidates": infeasible_summaries[:8]}, indent=2))
    trim_result = trim_inbound_surplus(best_candidate, data, env_dir, scratch)
    if trim_result["evaluation"].get("feasible") and float(trim_result["evaluation"]["objective"]) < float(best_payload["objective"]):
        best_candidate = trim_result["candidate"]
        best_payload.update(
            {
                "objective": float(trim_result["evaluation"]["objective"]),
                "regular_cost": trim_result["evaluation"]["regular_cost"],
                "expected_scenario_cost": trim_result["evaluation"]["expected_scenario_cost"],
                "worst_scenario_cost": trim_result["evaluation"]["worst_scenario_cost"],
                "trim_trials": trim_result["trim_trials"],
                "trimmed_lanes": trim_result["trimmed_lanes"],
            }
        )
    else:
        best_payload.update({"trim_trials": trim_result["trim_trials"], "trimmed_lanes": 0})

    write_solution(output, best_candidate)
    final_eval = validate_and_score(output, env_dir)
    if not final_eval.get("feasible"):
        raise RuntimeError(json.dumps(final_eval, indent=2, sort_keys=True))
    return {
        "status": "heuristic_feasible",
        "objective": final_eval["objective"],
        "best_bound": None,
        "mip_gap": None,
        "solution": str(output),
        "evaluation_objective": final_eval["objective"],
        "regular_cost": final_eval["regular_cost"],
        "expected_scenario_cost": final_eval["expected_scenario_cost"],
        "worst_scenario_cost": final_eval["worst_scenario_cost"],
        "candidate_count": len(candidate_specs),
        "mip_warm_start": bool(mip_payload),
        "selected": {
            "buffer_scale": best_payload["buffer_scale"],
            "mode": best_payload["mode"],
            "emergency_bias": best_payload["emergency_bias"],
        },
        "trim_trials": best_payload.get("trim_trials"),
        "trimmed_lanes": best_payload.get("trimmed_lanes"),
        "method": "deterministic multi-start inventory-buffer construction with scenario dispatch repair and inbound surplus trimming",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/petroleum_terminal_dro_inventory_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    payload = solve_heuristic(args.env_dir, args.output)
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

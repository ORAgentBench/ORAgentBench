#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    actual_arrival,
    actual_departure,
    adjusted_capacity,
    day_index,
    flag,
    lane_compatible,
    load_data,
    path_metrics,
    scenario_adjustment,
    terminal_compatible,
    to_float,
    to_int,
    transfer_minutes,
    validate_and_score,
)


def enumerate_paths(data: dict[str, Any], order: dict[str, str], scenario_id: str | None) -> list[dict[str, Any]]:
    max_legs = int(data["config"]["max_path_legs"])
    lanes_by_origin: dict[str, list[str]] = defaultdict(list)
    for lane_id, lane in data["lanes"].items():
        lanes_by_origin[lane["origin"]].append(lane_id)
    for lane_ids in lanes_by_origin.values():
        lane_ids.sort(key=lambda lid: (to_float(data["lanes"][lid], "depart_minute"), lid))

    results: list[dict[str, Any]] = []

    def dfs(current_terminal: str, current_time: float, path: list[str], seen: set[str]) -> None:
        if current_terminal == order["destination"] and path:
            metrics, errors = path_metrics(data, order, path, scenario_id)
            if not errors and metrics is not None:
                results.append({"lanes": tuple(path), **metrics})
            return
        if len(path) >= max_legs:
            return
        for lane_id in lanes_by_origin.get(current_terminal, []):
            if lane_id in seen:
                continue
            lane = data["lanes"][lane_id]
            if not lane_compatible(order, lane):
                continue
            if not terminal_compatible(data, order, lane["origin"]) or not terminal_compatible(data, order, lane["destination"]):
                continue
            if scenario_id is not None and adjusted_capacity(data, scenario_id, lane_id) <= 1e-6:
                continue
            depart = actual_departure(data, scenario_id, lane_id)
            if not path:
                if depart + 1e-6 < to_float(order, "ready_minute"):
                    continue
            else:
                if depart + 1e-6 < current_time + transfer_minutes(data, order, current_terminal):
                    continue
            dfs(lane["destination"], actual_arrival(data, scenario_id, lane_id), path + [lane_id], seen | {lane_id})

    dfs(order["origin"], to_float(order, "ready_minute"), [], set())
    unique: dict[tuple[str, ...], dict[str, Any]] = {}
    for item in results:
        unique[item["lanes"]] = item
    return list(unique.values())


def spot_extra_for(data: dict[str, Any], order: dict[str, str], scenario_id: str, reserved: tuple[str, ...], scenario_path: tuple[str, ...]) -> float:
    config = data["config"]
    reserved_set = set(reserved)
    teu = to_float(order, "teu")
    total = 0.0
    for lane_id in scenario_path:
        if lane_id not in reserved_set:
            total += (
                float(config["spot_surcharge_per_teu"])
                + float(config["unreserved_lane_penalty_per_teu"])
                + to_float(scenario_adjustment(data, scenario_id, lane_id), "spot_surcharge_per_teu")
            ) * teu
    return total


def build_and_solve(
    env_dir: Path,
    time_limit: float,
    mip_gap: float,
    quiet: bool,
) -> tuple[dict[str, Any], dict[str, Any]]:
    data = load_data(env_dir)
    config = data["config"]
    orders = data["orders"]
    scenarios = data["scenarios"]
    probabilities = {sid: to_float(row, "probability") for sid, row in scenarios.items()}

    base_paths = {oid: enumerate_paths(data, order, None) for oid, order in orders.items()}
    scenario_paths = {
        (oid, sid): enumerate_paths(data, order, sid)
        for oid, order in orders.items()
        for sid in scenarios
    }

    model = Model("synchromodal_freight_recovery")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    reject = {oid: model.addVar(vtype="B", name=f"reject_{oid}") for oid in orders}
    y: dict[tuple[str, int], Any] = {}
    z: dict[tuple[str, str, int], Any] = {}
    for oid, paths in base_paths.items():
        for p_idx, _ in enumerate(paths):
            y[oid, p_idx] = model.addVar(vtype="B", name=f"reserve_{oid}_{p_idx}")
        model.addCons(quicksum(y[oid, p_idx] for p_idx in range(len(paths))) + reject[oid] == 1, name=f"accept_or_reject_{oid}")
    for oid in orders:
        accepted_expr = quicksum(y[oid, p_idx] for p_idx in range(len(base_paths[oid])))
        for sid in scenarios:
            for q_idx, _ in enumerate(scenario_paths[oid, sid]):
                z[oid, sid, q_idx] = model.addVar(vtype="B", name=f"recourse_{oid}_{sid}_{q_idx}")
            model.addCons(
                quicksum(z[oid, sid, q_idx] for q_idx in range(len(scenario_paths[oid, sid]))) == accepted_expr,
                name=f"scenario_path_{oid}_{sid}",
            )

    for lane_id, lane in data["lanes"].items():
        terms = []
        for oid, order in orders.items():
            teu = to_float(order, "teu")
            for p_idx, path in enumerate(base_paths[oid]):
                if lane_id in path["lanes"]:
                    terms.append(teu * y[oid, p_idx])
        if terms:
            model.addCons(quicksum(terms) <= to_float(lane, "booking_capacity_teu"), name=f"booking_capacity_{lane_id}")

    operator_active = {}
    operator_shortfall = {}
    operator_use_expr = {}
    for (operator, day), contract in data["operator_contracts"].items():
        terms = []
        for oid, order in orders.items():
            teu = to_float(order, "teu")
            for p_idx, path in enumerate(base_paths[oid]):
                for lane_id in path["lanes"]:
                    lane = data["lanes"][lane_id]
                    if lane["operator"] == operator and day_index(to_float(lane, "depart_minute")) == day:
                        terms.append(teu * y[oid, p_idx])
        use_expr = quicksum(terms) if terms else 0.0
        active = model.addVar(vtype="B", name=f"operator_active_{operator}_{day}")
        shortfall = model.addVar(lb=0.0, name=f"operator_shortfall_{operator}_{day}")
        operator_active[operator, day] = active
        operator_shortfall[operator, day] = shortfall
        operator_use_expr[operator, day] = use_expr
        model.addCons(use_expr <= to_float(contract, "max_booking_teu") * active, name=f"operator_max_{operator}_{day}")
        model.addCons(shortfall >= to_float(contract, "min_booking_teu") * active - use_expr, name=f"operator_shortfall_{operator}_{day}")

    for sid in scenarios:
        for lane_id in data["lanes"]:
            terms = []
            for oid, order in orders.items():
                teu = to_float(order, "teu")
                for q_idx, path in enumerate(scenario_paths[oid, sid]):
                    if lane_id in path["lanes"]:
                        terms.append(teu * z[oid, sid, q_idx])
            if terms:
                model.addCons(quicksum(terms) <= adjusted_capacity(data, sid, lane_id), name=f"lane_capacity_{sid}_{lane_id}")

    scenario_resource_costs: dict[str, Any] = {}
    for sid in scenarios:
        scenario_resource_cost = 0.0
        terminal_terms: dict[tuple[str, int], list[Any]] = defaultdict(list)
        resource_terms: dict[tuple[str, int, str], list[Any]] = defaultdict(list)
        for oid, order in orders.items():
            teu = to_float(order, "teu")
            for q_idx, path in enumerate(scenario_paths[oid, sid]):
                for terminal_id, day, _ in path["terminal_events"]:
                    terminal_terms[terminal_id, day].append(teu * z[oid, sid, q_idx])
                for terminal_id, day, resource_type, _ in path["resource_events"]:
                    resource_terms[terminal_id, day, resource_type].append(teu * z[oid, sid, q_idx])
        for (terminal_id, day), terms in terminal_terms.items():
            capacity = data["terminal_limits"].get((sid, terminal_id, day))
            if capacity is not None:
                model.addCons(quicksum(terms) <= capacity, name=f"terminal_{sid}_{terminal_id}_{day}")
        for (terminal_id, day, resource_type), terms in resource_terms.items():
            row = data["terminal_resource_limits"].get((sid, terminal_id, day, resource_type))
            if row is not None:
                overflow = model.addVar(lb=0.0, name=f"resource_overflow_{sid}_{terminal_id}_{day}_{resource_type}")
                model.addCons(
                    overflow >= quicksum(terms) - to_float(row, "capacity_teu"),
                    name=f"resource_overflow_link_{sid}_{terminal_id}_{day}_{resource_type}",
                )
                scenario_resource_cost += to_float(row, "overflow_cost_per_teu") * overflow
        scenario_resource_costs[sid] = scenario_resource_cost

    for priority, minimum in data["service_requirements"].items():
        terms = []
        for oid, order in orders.items():
            if order["priority"] != priority:
                continue
            accepted_expr = quicksum(y[oid, p_idx] for p_idx in range(len(base_paths[oid])))
            terms.append(to_float(order, "teu") * accepted_expr)
        model.addCons(quicksum(terms) >= minimum, name=f"service_floor_{priority}")

    min_share = float(config["min_nonroad_teu_share"])
    base_nonroad = []
    base_total = []
    for oid in orders:
        for p_idx, path in enumerate(base_paths[oid]):
            base_nonroad.append(path["nonroad_teu"] * y[oid, p_idx])
            base_total.append(path["total_lane_teu"] * y[oid, p_idx])
    model.addCons(quicksum(base_nonroad) >= min_share * quicksum(base_total), name="base_modal_share")
    for sid in scenarios:
        nonroad = []
        total = []
        for oid in orders:
            for q_idx, path in enumerate(scenario_paths[oid, sid]):
                nonroad.append(path["nonroad_teu"] * z[oid, sid, q_idx])
                total.append(path["total_lane_teu"] * z[oid, sid, q_idx])
        model.addCons(quicksum(nonroad) >= min_share * quicksum(total), name=f"scenario_modal_share_{sid}")

    first_stage = quicksum(to_float(orders[oid], "reject_penalty") * reject[oid] for oid in orders)
    for oid in orders:
        for p_idx, path in enumerate(base_paths[oid]):
            first_stage += path["booking_cost"] * y[oid, p_idx]
    for (operator, day), contract in data["operator_contracts"].items():
        first_stage += to_float(contract, "activation_cost") * operator_active[operator, day]
        first_stage += to_float(contract, "shortfall_cost_per_teu") * operator_shortfall[operator, day]

    scenario_cost_expr: dict[str, Any] = {}
    for sid in scenarios:
        cost = scenario_resource_costs.get(sid, 0.0)
        emissions = 0.0
        for oid, order in orders.items():
            for q_idx, q_path in enumerate(scenario_paths[oid, sid]):
                zvar = z[oid, sid, q_idx]
                cost += (q_path["move_cost"] + q_path["transfer_cost"] + q_path["late_cost"]) * zvar
                emissions += q_path["emissions"] * zvar
                for p_idx, p_path in enumerate(base_paths[oid]):
                    extra = spot_extra_for(data, order, sid, p_path["lanes"], q_path["lanes"])
                    if extra <= 1e-9:
                        continue
                    w = model.addVar(vtype="B", name=f"switch_{oid}_{sid}_{p_idx}_{q_idx}")
                    model.addCons(w <= y[oid, p_idx])
                    model.addCons(w <= zvar)
                    model.addCons(w >= y[oid, p_idx] + zvar - 1)
                    cost += extra * w
        emission_excess = model.addVar(lb=0.0, name=f"emission_excess_{sid}")
        model.addCons(emission_excess >= emissions - float(config["emission_cap_kg_per_scenario"]))
        cost += float(config["emission_penalty_per_kg"]) * emission_excess
        scenario_cost_expr[sid] = cost

    eta = model.addVar(lb=0.0, name="tail_eta")
    tail_terms = []
    for sid, expr in scenario_cost_expr.items():
        excess = model.addVar(lb=0.0, name=f"tail_excess_{sid}")
        model.addCons(excess >= expr - eta, name=f"tail_excess_link_{sid}")
        tail_terms.append(probabilities[sid] * excess)
    expected = quicksum(probabilities[sid] * scenario_cost_expr[sid] for sid in scenarios)
    cvar = eta + (1.0 / (1.0 - float(config["tail_risk_alpha"]))) * quicksum(tail_terms)
    model.setMinimize()
    model.setObjective(first_stage + expected + float(config["tail_risk_weight"]) * cvar)
    model.optimize()

    if model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible policy; status={model.getStatus()}")

    solution_orders = []
    for oid in orders:
        if model.getVal(reject[oid]) > 0.5:
            solution_orders.append({"order_id": oid, "accept": False, "reserved_path": [], "scenario_plans": []})
            continue
        selected_base = None
        for p_idx, path in enumerate(base_paths[oid]):
            if model.getVal(y[oid, p_idx]) > 0.5:
                selected_base = path
                break
        if selected_base is None:
            raise RuntimeError(f"No reserved path selected for accepted order {oid}")
        scenario_plans = []
        for sid in scenarios:
            selected = None
            for q_idx, path in enumerate(scenario_paths[oid, sid]):
                if model.getVal(z[oid, sid, q_idx]) > 0.5:
                    selected = path
                    break
            if selected is None:
                raise RuntimeError(f"No scenario path selected for order {oid} in {sid}")
            scenario_plans.append({"scenario_id": sid, "path": list(selected["lanes"])})
        solution_orders.append(
            {
                "order_id": oid,
                "accept": True,
                "reserved_path": list(selected_base["lanes"]),
                "scenario_plans": scenario_plans,
            }
        )

    payload = {"orders": solution_orders}
    diagnostics = {
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "gap": model.getGap(),
        "base_path_counts": {oid: len(paths) for oid, paths in base_paths.items()},
        "scenario_path_count_min": min(len(paths) for paths in scenario_paths.values()),
        "scenario_path_count_max": max(len(paths) for paths in scenario_paths.values()),
    }
    return payload, diagnostics


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=str(DEFAULT_ENV_DIR))
    parser.add_argument("--output", default="")
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    env_dir = Path(args.env_dir)
    solution, diagnostics = build_and_solve(env_dir, args.time_limit, args.mip_gap, args.quiet)
    output = Path(args.output) if args.output else Path("/private/tmp/synchromodal_freight_recovery_solution.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    evaluation = validate_and_score(output, env_dir)
    diagnostics["output"] = str(output)
    diagnostics["evaluation"] = evaluation
    print(json.dumps(diagnostics, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

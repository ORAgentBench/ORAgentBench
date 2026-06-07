#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    f,
    flag,
    fleet_can_serve,
    load_data,
    ordered_periods,
    service_floor,
    validate_and_score,
)


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    config = data["config"]
    warehouses = data["warehouses"]
    items = data["items"]
    zones = data["zones"]
    scenarios = data["scenarios"]
    lanes = data["lanes"]
    periods = ordered_periods(data)
    fleets = data["fleets"]

    model = Model("disaster_relief_prepositioning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    open_wh = {w: model.addVar(vtype="B", name=f"open_{w}") for w in warehouses}
    stock = {
        (w, i): model.addVar(lb=0.0, name=f"stock_{w}_{i}")
        for w in warehouses
        for i in items
    }

    ship = {}
    for s in scenarios:
        for p in periods:
            for (w, z), lane in lanes.items():
                impact = data["impacts"][(s, p, w, z)]
                for i, item in items.items():
                    for ft, fleet in fleets.items():
                        ok, _ = fleet_can_serve(fleet, item, lane, impact)
                        if ok:
                            ship[(s, p, w, z, i, ft)] = model.addVar(lb=0.0, name=f"ship_{s}_{p}_{w}_{z}_{i}_{ft}")

    procure = {
        (s, p, z, i): model.addVar(lb=0.0, name=f"procure_{s}_{p}_{z}_{i}")
        for s in scenarios
        for p in periods
        for z in zones
        for i in items
    }
    unmet = {
        (s, p, z, i): model.addVar(lb=0.0, name=f"unmet_{s}_{p}_{z}_{i}")
        for s in scenarios
        for p in periods
        for z in zones
        for i in items
    }

    model.addCons(quicksum(open_wh[w] for w in warehouses) <= int(config["max_open_warehouses"]), name="max_open")
    model.addCons(
        quicksum(open_wh[w] for w, row in warehouses.items() if flag(row, "cold_chain"))
        >= int(config["min_open_cold_chain_warehouses"]),
        name="min_cold_chain",
    )

    first_stage = quicksum(f(warehouses[w], "open_cost") * open_wh[w] for w in warehouses)
    for w, warehouse in warehouses.items():
        model.addCons(
            quicksum(f(items[i], "unit_volume") * stock[(w, i)] for i in items)
            <= f(warehouse, "storage_capacity") * open_wh[w],
            name=f"storage_{w}",
        )
        for i, item in items.items():
            model.addCons(stock[(w, i)] <= f(item, "max_stock_per_warehouse") * open_wh[w], name=f"stock_cap_{w}_{i}")
            if flag(item, "cold_chain_required") and not flag(warehouse, "cold_chain"):
                model.addCons(stock[(w, i)] == 0, name=f"cold_chain_{w}_{i}")
            first_stage += f(item, "preposition_cost") * stock[(w, i)]

    model.addCons(first_stage <= float(config["planning_budget"]), name="planning_budget")

    scenario_cost_exprs = {}
    for s, scenario in scenarios.items():
        scenario_cost = 0.0

        for z in zones:
            for i in items:
                total_inbound = quicksum(
                    var
                    for (sid, _p, _w, zid, iid, _ft), var in ship.items()
                    if sid == s and zid == z and iid == i
                )
                demand = data["demands"][(s, z, i)]
                model.addCons(
                    total_inbound
                    + quicksum(procure[(s, p, z, i)] for p in periods)
                    + quicksum(unmet[(s, p, z, i)] for p in periods)
                    == demand,
                    name=f"balance_{s}_{z}_{i}",
                )
                cumulative = 0.0
                for p in periods:
                    cumulative += quicksum(
                        var
                        for (sid, pid, _w, zid, iid, _ft), var in ship.items()
                        if sid == s and pid == p and zid == z and iid == i
                    ) + procure[(s, p, z, i)]
                    target = (
                        demand
                        * service_floor(zones[z], i)
                        * data["period_targets"][(zones[z]["priority_class"], i, p)]
                    )
                    model.addCons(cumulative >= target, name=f"period_service_{s}_{p}_{z}_{i}")
                model.addCons(
                    quicksum(procure[(s, p, z, i)] for p in periods)
                    <= demand * f(zones[z], "emergency_procure_limit_fraction"),
                    name=f"local_procure_{s}_{z}_{i}",
                )

        for i in items:
            model.addCons(
                quicksum(procure[(s, p, z, i)] for p in periods for z in zones) <= f(scenario, f"{i}_procure_cap"),
                name=f"procure_cap_{s}_{i}",
            )

        for w, warehouse in warehouses.items():
            availability = data["availability"][(s, w)]
            for i in items:
                model.addCons(
                    quicksum(
                        var
                        for (sid, _p, wid, _z, iid, _ft), var in ship.items()
                        if sid == s and wid == w and iid == i
                    )
                    <= f(availability, "usable_fraction") * stock[(w, i)],
                    name=f"usable_stock_{s}_{w}_{i}",
                )
            model.addCons(
                quicksum(
                    f(items[i], "load_factor") * var
                    for (sid, _p, wid, _z, i, _ft), var in ship.items()
                    if sid == s and wid == w
                )
                <= f(warehouse, "outbound_capacity") * f(availability, "outbound_multiplier"),
                name=f"outbound_{s}_{w}",
            )

        for p in periods:
            for (w, z), lane in lanes.items():
                impact = data["impacts"][(s, p, w, z)]
                load = quicksum(
                    f(items[i], "load_factor") * var
                    for (sid, pid, wid, zid, i, _ft), var in ship.items()
                    if sid == s and pid == p and wid == w and zid == z
                )
                model.addCons(load <= f(lane, "base_capacity") * f(impact, "capacity_multiplier"), name=f"lane_{s}_{p}_{w}_{z}")
                for i, item in items.items():
                    for ft, fleet in fleets.items():
                        var = ship.get((s, p, w, z, i, ft))
                        if var is None:
                            continue
                        slow_hours = max(0.0, f(impact, "travel_time_hours") - f(zones[z], "target_response_hours"))
                        unit_cost = f(item, "load_factor") * (
                            f(lane, "transport_cost_per_load")
                            + f(impact, "extra_transport_cost_per_load")
                            + slow_hours
                            * float(config["late_response_penalty_per_load_hour"])
                            * f(data["periods"][p], "delay_penalty_multiplier")
                            + f(fleet, "fixed_trip_cost") / f(fleet, "capacity_load")
                        )
                        scenario_cost += unit_cost * var

            for w in warehouses:
                availability = data["availability"][(s, w)]
                for ft, fleet in fleets.items():
                    key = (w, p, ft)
                    trips = f(data["warehouse_fleet"][key], "available_trips") if key in data["warehouse_fleet"] else 0.0
                    model.addCons(
                        quicksum(
                            f(items[i], "load_factor") * var
                            for (sid, pid, wid, _z, i, fleet_id), var in ship.items()
                            if sid == s and pid == p and wid == w and fleet_id == ft
                        )
                        <= trips * f(fleet, "capacity_load") * f(availability, "outbound_multiplier"),
                        name=f"fleet_{s}_{p}_{w}_{ft}",
                    )

        for z, zone in zones.items():
            for i, item in items.items():
                multiplier = {"critical": 1.40, "remote": 1.15, "standard": 1.00}[zone["priority_class"]]
                for p in periods:
                    scenario_cost += f(item, "emergency_procure_cost") * procure[(s, p, z, i)]
                    scenario_cost += f(item, "shortage_penalty") * multiplier * unmet[(s, p, z, i)]

        for i in items:
            critical_zones = [z for z, row in zones.items() if row["priority_class"] == "critical"]
            other_zones = [z for z, row in zones.items() if row["priority_class"] != "critical"]
            for crit in critical_zones:
                crit_demand = data["demands"][(s, crit, i)]
                crit_delivered = (
                    quicksum(
                        var
                        for (sid, _p, _w, z, iid, _ft), var in ship.items()
                        if sid == s and z == crit and iid == i
                    )
                    + quicksum(procure[(s, p, crit, i)] for p in periods)
                )
                for other in other_zones:
                    other_demand = data["demands"][(s, other, i)]
                    other_delivered = (
                        quicksum(
                            var
                            for (sid, _p, _w, z, iid, _ft), var in ship.items()
                            if sid == s and z == other and iid == i
                        )
                        + quicksum(procure[(s, p, other, i)] for p in periods)
                    )
                    model.addCons(
                        crit_delivered / crit_demand + float(config["fairness_gap"]) >= other_delivered / other_demand,
                        name=f"fairness_{s}_{i}_{crit}_{other}",
                    )

        scenario_cost_exprs[s] = scenario_cost

    eta = model.addVar(lb=0.0, name="tail_eta")
    excess = {}
    for s in scenarios:
        excess[s] = model.addVar(lb=0.0, name=f"tail_excess_{s}")
        model.addCons(excess[s] >= scenario_cost_exprs[s] - eta, name=f"tail_link_{s}")

    expected = quicksum(f(scenarios[s], "probability") * scenario_cost_exprs[s] for s in scenarios)
    tail = eta + (1.0 / (1.0 - float(config["tail_risk_alpha"]))) * quicksum(
        f(scenarios[s], "probability") * excess[s] for s in scenarios
    )
    model.setObjective(first_stage + expected + float(config["tail_risk_weight"]) * tail, "minimize")
    model.optimize()

    status = str(model.getStatus())
    if model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible solution. status={status}")

    solution = {
        "open": {w: model.getVal(open_wh[w]) > 0.5 for w in warehouses},
        "stock": {(w, i): max(0.0, model.getVal(var)) for (w, i), var in stock.items()},
        "ship": {key: max(0.0, model.getVal(var)) for key, var in ship.items()},
        "procure": {(s, p, z, i): max(0.0, model.getVal(var)) for (s, p, z, i), var in procure.items()},
        "unmet": {(s, p, z, i): max(0.0, model.getVal(var)) for (s, p, z, i), var in unmet.items()},
    }
    summary = {
        "status": status,
        "objective": float(model.getObjVal()),
        "best_bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "solving_time": float(model.getSolvingTime()),
        "nodes": int(model.getNNodes()),
    }
    return solution, summary


def write_solution(path: Path, solution: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.writer(fobj)
        writer.writerow(["row_type", "scenario_id", "period_id", "warehouse_id", "zone_id", "item_id", "fleet_type", "quantity", "decision"])
        for warehouse_id, is_open in sorted(solution["open"].items()):
            writer.writerow(["warehouse", "", "", warehouse_id, "", "", "", "", "open" if is_open else "closed"])
        for warehouse_id, item_id in sorted(solution["stock"]):
            writer.writerow(["inventory", "", "", warehouse_id, "", item_id, "", f"{solution['stock'][(warehouse_id, item_id)]:.6f}", "stock"])
        for scenario_id, period_id, warehouse_id, zone_id, item_id, fleet_type in sorted(solution["ship"]):
            qty = solution["ship"][(scenario_id, period_id, warehouse_id, zone_id, item_id, fleet_type)]
            if qty > 1e-6:
                writer.writerow(["ship", scenario_id, period_id, warehouse_id, zone_id, item_id, fleet_type, f"{qty:.6f}", "ship"])
        for scenario_id, period_id, zone_id, item_id in sorted(solution["procure"]):
            writer.writerow(["procure", scenario_id, period_id, "", zone_id, item_id, "", f"{solution['procure'][(scenario_id, period_id, zone_id, item_id)]:.6f}", "procure"])
        for scenario_id, period_id, zone_id, item_id in sorted(solution["unmet"]):
            writer.writerow(["unmet", scenario_id, period_id, "", zone_id, item_id, "", f"{solution['unmet'][(scenario_id, period_id, zone_id, item_id)]:.6f}", "unmet"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/disaster_relief_prepositioning_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    solution, summary = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    write_solution(args.output, solution)
    evaluation = validate_and_score(args.output, args.env_dir)
    print(json.dumps({"solver": summary, "evaluation": evaluation}, indent=2, sort_keys=True))
    if not evaluation.get("feasible"):
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

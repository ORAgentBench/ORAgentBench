#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    f,
    flag,
    fleet_can_dispatch,
    load_data,
    ordered_periods,
    service_floor,
    validate_and_score,
)


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    config = data["config"]
    periods = ordered_periods(data)
    model = Model("medical_supply_dro_response")
    if quiet:
        model.hideOutput()
    effective_mip_gap = max(float(mip_gap), 0.003)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", effective_mip_gap)

    open_wh = {w: model.addVar(vtype="B", name=f"open_{w}") for w in data["warehouses"]}
    active_supplier = {u: model.addVar(vtype="B", name=f"active_{u}") for u in data["suppliers"]}
    stock = {(w, i): model.addVar(lb=0.0, name=f"stock_{w}_{i}") for w in data["warehouses"] for i in data["items"]}
    reserve = {(u, i): model.addVar(lb=0.0, name=f"reserve_{u}_{i}") for u in data["suppliers"] for i in data["items"]}

    model.addCons(quicksum(open_wh[w] for w in data["warehouses"]) <= int(config["max_open_warehouses"]))
    model.addCons(quicksum(open_wh[w] for w, row in data["warehouses"].items() if flag(row, "cold_chain")) >= int(config["min_open_cold_chain_warehouses"]))
    model.addCons(quicksum(active_supplier[u] for u in data["suppliers"]) >= int(config["min_active_suppliers"]))

    first_stage = 0.0
    for w, warehouse in data["warehouses"].items():
        first_stage += f(warehouse, "open_cost") * open_wh[w]
        model.addCons(quicksum(f(data["items"][i], "unit_volume") * stock[(w, i)] for i in data["items"]) <= f(warehouse, "storage_capacity") * open_wh[w])
        for i, item in data["items"].items():
            model.addCons(stock[(w, i)] <= f(item, "max_stock_per_warehouse") * open_wh[w])
            if flag(item, "cold_chain_required") and not flag(warehouse, "cold_chain"):
                model.addCons(stock[(w, i)] == 0)
            first_stage += f(item, "preposition_cost") * stock[(w, i)]

    for u, supplier in data["suppliers"].items():
        first_stage += f(supplier, "activation_cost") * active_supplier[u]
        model.addCons(
            quicksum(f(data["supplier_item_capacity"][(u, i)], "labor_hours_per_unit") * reserve[(u, i)] for i in data["items"])
            <= f(supplier, "line_hours") * active_supplier[u]
        )
        for i, item in data["items"].items():
            cap_row = data["supplier_item_capacity"][(u, i)]
            model.addCons(reserve[(u, i)] <= f(cap_row, "max_reserved_capacity") * active_supplier[u])
            if flag(item, "cold_chain_required") and not flag(supplier, "cold_chain_certified"):
                model.addCons(reserve[(u, i)] == 0)
            first_stage += f(item, "capacity_reserve_cost") * reserve[(u, i)]

    model.addCons(first_stage <= float(config["planning_budget"]))

    produce = {(s, p, u, i): model.addVar(lb=0.0, name=f"produce_{s}_{p}_{u}_{i}") for s in data["scenarios"] for p in periods for u in data["suppliers"] for i in data["items"]}
    setup = {
        (s, p, u, i): model.addVar(vtype="B", name=f"setup_{s}_{p}_{u}_{i}")
        for s in data["scenarios"]
        for p in periods
        for u in data["suppliers"]
        for i in data["items"]
        if f(data["supplier_item_capacity"][(u, i)], "max_reserved_capacity") > 0
    }
    inbound = {}
    for s in data["scenarios"]:
        for p in periods:
            for (u, w), lane in data["supplier_lanes"].items():
                for i, item in data["items"].items():
                    if flag(item, "cold_chain_required") and not flag(lane, "cold_chain_supported"):
                        continue
                    inbound[(s, p, u, w, i)] = model.addVar(lb=0.0, name=f"inbound_{s}_{p}_{u}_{w}_{i}")

    dispatch = {}
    for s in data["scenarios"]:
        for p in periods:
            for (w, c), lane in data["clinic_lanes"].items():
                impact = data["road_impacts"][(s, p, w, c)]
                for i in data["items"]:
                    for ft in data["fleets"]:
                        ok, _reason = fleet_can_dispatch(data, ft, i, w, c, impact)
                        if ok:
                            dispatch[(s, p, w, c, i, ft)] = model.addVar(lb=0.0, name=f"dispatch_{s}_{p}_{w}_{c}_{i}_{ft}")

    expedite = {(s, p, c, i): model.addVar(lb=0.0, name=f"expedite_{s}_{p}_{c}_{i}") for s in data["scenarios"] for p in periods for c in data["clinics"] for i in data["items"]}
    unmet = {(s, p, c, i): model.addVar(lb=0.0, name=f"unmet_{s}_{p}_{c}_{i}") for s in data["scenarios"] for p in periods for c in data["clinics"] for i in data["items"]}
    inv = {(s, p, w, i): model.addVar(lb=0.0, name=f"inv_{s}_{p}_{w}_{i}") for s in data["scenarios"] for p in periods for w in data["warehouses"] for i in data["items"]}

    scenario_cost = {}
    for s, scenario in data["scenarios"].items():
        cost = 0.0
        for p_idx, p in enumerate(periods):
            for u in data["suppliers"]:
                model.addCons(
                    quicksum(setup.get((s, p, u, i), 0.0) for i in data["items"])
                    <= int(float(data["suppliers"][u]["max_daily_item_setups"]))
                )
                model.addCons(
                    quicksum(
                        f(data["supplier_item_capacity"][(u, i)], "labor_hours_per_unit") * produce[(s, p, u, i)]
                        + f(data["supplier_item_capacity"][(u, i)], "setup_hours") * setup.get((s, p, u, i), 0.0)
                        for i in data["items"]
                    )
                    <= f(data["suppliers"][u], "line_hours") * f(data["supplier_availability"][(s, p, u)], "capacity_multiplier")
                )
                for i, item in data["items"].items():
                    cap_row = data["supplier_item_capacity"][(u, i)]
                    model.addCons(produce[(s, p, u, i)] <= reserve[(u, i)] * f(data["supplier_availability"][(s, p, u)], "capacity_multiplier"))
                    if (s, p, u, i) in setup:
                        model.addCons(produce[(s, p, u, i)] <= f(cap_row, "max_reserved_capacity") * setup[(s, p, u, i)])
                        model.addCons(produce[(s, p, u, i)] >= f(cap_row, "min_batch_quantity") * setup[(s, p, u, i)])
                        cost += f(cap_row, "setup_cost") * setup[(s, p, u, i)]
                    cost += f(item, "production_cost") * produce[(s, p, u, i)]
                    model.addCons(
                        quicksum(var for (ss, pp, uu, _w, ii), var in inbound.items() if ss == s and pp == p and uu == u and ii == i)
                        <= produce[(s, p, u, i)]
                    )

            for (u, w), lane in data["supplier_lanes"].items():
                impact = data["supplier_lane_impacts"][(s, p, u, w)]
                model.addCons(
                    quicksum(f(data["items"][i], "load_factor") * var for (ss, pp, uu, ww, i), var in inbound.items() if ss == s and pp == p and uu == u and ww == w)
                    <= f(lane, "base_capacity") * f(impact, "capacity_multiplier")
                )
                for i in data["items"]:
                    var = inbound.get((s, p, u, w, i))
                    if var is not None:
                        cost += f(data["items"][i], "load_factor") * f(lane, "transport_cost_per_load") * f(impact, "cost_multiplier") * var

            for w, warehouse in data["warehouses"].items():
                availability = data["warehouse_availability"][(s, p, w)]
                storage_expr = 0.0
                for i, item in data["items"].items():
                    current_inbound_sum = quicksum(var for (ss, pp, _u, ww, ii), var in inbound.items() if ss == s and pp == p and ww == w and ii == i)
                    release_lag = int(float(item.get("quality_release_lag_periods", config.get("quality_release_default_lag_periods", 0))))
                    if release_lag <= 0:
                        released_inbound_sum = current_inbound_sum
                        quarantined_sum = 0.0
                    else:
                        released_inbound_sum = (
                            quicksum(var for (ss, pp, _u, ww, ii), var in inbound.items() if ss == s and pp == periods[p_idx - release_lag] and ww == w and ii == i)
                            if p_idx >= release_lag
                            else 0.0
                        )
                        quarantine_start = max(0, p_idx - release_lag + 1)
                        quarantined_sum = quicksum(
                            var
                            for (ss, pp, _u, ww, ii), var in inbound.items()
                            if ss == s and ww == w and ii == i and pp in set(periods[quarantine_start : p_idx + 1])
                        )
                    dispatch_sum = quicksum(var for (ss, pp, ww, _c, ii, _ft), var in dispatch.items() if ss == s and pp == p and ww == w and ii == i)
                    returns = 0.0
                    if i == "oxygen" and p_idx >= int(config["oxygen_return_lag_periods"]):
                        return_period = periods[p_idx - int(config["oxygen_return_lag_periods"])]
                        returns = float(config["oxygen_return_fraction"]) * quicksum(
                            var for (ss, pp, ww, _c, ii, _ft), var in dispatch.items()
                            if ss == s and pp == return_period and ww == w and ii == i
                        )
                    previous = stock[(w, i)] if p_idx == 0 else inv[(s, periods[p_idx - 1], w, i)]
                    model.addCons(inv[(s, p, w, i)] == previous + released_inbound_sum + returns - dispatch_sum)
                    storage_expr += f(item, "unit_volume") * (inv[(s, p, w, i)] + quarantined_sum)
                    cost += f(item, "holding_cost") * (inv[(s, p, w, i)] + quarantined_sum)
                model.addCons(storage_expr <= f(warehouse, "storage_capacity") * f(availability, "storage_multiplier"))
                model.addCons(
                    quicksum(f(data["items"][i], "load_factor") * var for (ss, pp, ww, _c, i, _ft), var in dispatch.items() if ss == s and pp == p and ww == w)
                    <= f(warehouse, "outbound_capacity") * f(availability, "outbound_multiplier")
                )
                for ft, fleet in data["fleets"].items():
                    fleet_cap = f(data["warehouse_fleet"][(w, p, ft)], "available_trips") * f(fleet, "capacity_load") * f(availability, "outbound_multiplier")
                    model.addCons(
                        quicksum(f(data["items"][i], "load_factor") * var for (ss, pp, ww, _c, i, fft), var in dispatch.items() if ss == s and pp == p and ww == w and fft == ft)
                        <= fleet_cap
                    )

            for (w, c), lane in data["clinic_lanes"].items():
                impact = data["road_impacts"][(s, p, w, c)]
                model.addCons(
                    quicksum(f(data["items"][i], "load_factor") * var for (ss, pp, ww, cc, i, _ft), var in dispatch.items() if ss == s and pp == p and ww == w and cc == c)
                    <= f(lane, "base_capacity") * f(impact, "capacity_multiplier")
                )
                for i, item in data["items"].items():
                    for ft, fleet in data["fleets"].items():
                        var = dispatch.get((s, p, w, c, i, ft))
                        if var is None:
                            continue
                        late = max(0.0, f(impact, "travel_time_hours") - f(data["clinics"][c], "target_response_hours"))
                        unit = f(item, "load_factor") * (
                            f(lane, "transport_cost_per_load")
                            + f(impact, "extra_transport_cost_per_load")
                            + late * float(config["late_response_penalty_per_load_hour"]) * f(data["periods"][p], "delay_multiplier")
                            + f(fleet, "fixed_trip_cost") / f(fleet, "capacity_load")
                        )
                        cost += unit * var

            for c, clinic in data["clinics"].items():
                model.addCons(
                    quicksum(f(data["items"][i], "load_factor") * var for (ss, pp, _w, cc, i, _ft), var in dispatch.items() if ss == s and pp == p and cc == c)
                    <= f(clinic, "receiving_capacity")
                )
                model.addCons(
                    quicksum(var for (ss, pp, _w, cc, i, _ft), var in dispatch.items() if ss == s and pp == p and cc == c and flag(data["items"][i], "cold_chain_required"))
                    + quicksum(expedite[(s, p, c, i)] for i in data["items"] if flag(data["items"][i], "cold_chain_required"))
                    <= f(clinic, "cold_storage_capacity")
                )
                for i, item in data["items"].items():
                    delivered = quicksum(var for (ss, pp, _w, cc, ii, _ft), var in dispatch.items() if ss == s and pp == p and cc == c and ii == i)
                    demand = data["demands"][(s, p, c, i)]
                    model.addCons(delivered + expedite[(s, p, c, i)] + unmet[(s, p, c, i)] == demand)
                    model.addCons(expedite[(s, p, c, i)] <= demand * f(clinic, "local_procure_fraction"))
                    cost += f(item, "expedite_cost") * expedite[(s, p, c, i)]
                    mult = {"critical": 1.45, "remote": 1.18, "standard": 1.0}[clinic["priority_class"]]
                    cost += f(item, "shortage_penalty") * mult * unmet[(s, p, c, i)]
                    cumulative_served = quicksum(
                        quicksum(var for (ss, pp, _w, cc, ii, _ft), var in dispatch.items() if ss == s and pp == prior and cc == c and ii == i)
                        + expedite[(s, prior, c, i)]
                        for prior in periods[: p_idx + 1]
                    )
                    cumulative_demand = sum(data["demands"][(s, prior, c, i)] for prior in periods[: p_idx + 1])
                    model.addCons(cumulative_served >= cumulative_demand * service_floor(clinic, i) * data["service_targets"][(clinic["priority_class"], i, p)])

            for i in data["items"]:
                model.addCons(quicksum(expedite[(s, p, c, i)] for c in data["clinics"]) <= data["expedite_caps"][(s, i)])

        for i in data["items"]:
            critical = [c for c, row in data["clinics"].items() if row["priority_class"] == "critical"]
            others = [c for c, row in data["clinics"].items() if row["priority_class"] != "critical"]
            for crit in critical:
                crit_served = quicksum(
                    quicksum(var for (ss, pp, _w, cc, ii, _ft), var in dispatch.items() if ss == s and pp == p and cc == crit and ii == i)
                    + expedite[(s, p, crit, i)]
                    for p in periods
                )
                crit_demand = sum(data["demands"][(s, p, crit, i)] for p in periods)
                for other in others:
                    other_served = quicksum(
                        quicksum(var for (ss, pp, _w, cc, ii, _ft), var in dispatch.items() if ss == s and pp == p and cc == other and ii == i)
                        + expedite[(s, p, other, i)]
                        for p in periods
                    )
                    other_demand = sum(data["demands"][(s, p, other, i)] for p in periods)
                    model.addCons(crit_served / max(crit_demand, 1e-6) + float(config["fairness_gap"]) >= other_served / max(other_demand, 1e-6))

        scenario_cost[s] = cost

    high = model.addVar(lb=0.0, name="high_scenario_cost")
    low = model.addVar(lb=0.0, name="low_scenario_cost")
    eta = model.addVar(lb=0.0, name="cvar_eta")
    excess = {s: model.addVar(lb=0.0, name=f"cvar_excess_{s}") for s in data["scenarios"]}
    for s in data["scenarios"]:
        model.addCons(high >= scenario_cost[s])
        model.addCons(low <= scenario_cost[s])
        model.addCons(excess[s] >= scenario_cost[s] - eta)

    expected = quicksum(f(data["scenarios"][s], "probability") * scenario_cost[s] for s in data["scenarios"])
    cvar = eta + (1.0 / max(1.0 - float(config["tail_risk_alpha"]), 1e-6)) * quicksum(f(data["scenarios"][s], "probability") * excess[s] for s in data["scenarios"])
    objective = first_stage + expected + float(config["ambiguity_radius"]) * (high - low) + float(config["tail_risk_weight"]) * cvar
    model.setObjective(objective, "minimize")
    model.optimize()
    return model, data, {
        "open_wh": open_wh,
        "active_supplier": active_supplier,
        "stock": stock,
        "reserve": reserve,
        "setup": setup,
        "produce": produce,
        "inbound": inbound,
        "dispatch": dispatch,
        "expedite": expedite,
        "unmet": unmet,
    }


def value(model: Model, var) -> float:
    try:
        return float(model.getVal(var))
    except Exception:
        return 0.0


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    periods = ordered_periods(data)
    header = ["row_type", "scenario_id", "period_id", "origin_id", "destination_id", "clinic_id", "item_id", "fleet_type", "quantity", "decision"]
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=header)
        writer.writeheader()
        for w in data["warehouses"]:
            writer.writerow({"row_type": "warehouse", "origin_id": w, "decision": "open" if value(model, variables["open_wh"][w]) > 0.5 else "closed"})
        for u in data["suppliers"]:
            writer.writerow({"row_type": "supplier", "origin_id": u, "decision": "active" if value(model, variables["active_supplier"][u]) > 0.5 else "inactive"})
        for w in data["warehouses"]:
            for i in data["items"]:
                writer.writerow({"row_type": "stock", "origin_id": w, "item_id": i, "quantity": f"{max(0.0, value(model, variables['stock'][(w, i)])):.6f}", "decision": "stock"})
        for u in data["suppliers"]:
            for i in data["items"]:
                writer.writerow({"row_type": "reserve", "origin_id": u, "item_id": i, "quantity": f"{max(0.0, value(model, variables['reserve'][(u, i)])):.6f}", "decision": "reserve"})
        for key, var in variables["produce"].items():
            qty = value(model, var)
            if qty > 1e-7:
                s, p, u, i = key
                writer.writerow({"row_type": "produce", "scenario_id": s, "period_id": p, "origin_id": u, "item_id": i, "quantity": f"{qty:.6f}", "decision": "produce"})
        for key, var in variables["inbound"].items():
            qty = value(model, var)
            if qty > 1e-7:
                s, p, u, w, i = key
                writer.writerow({"row_type": "inbound", "scenario_id": s, "period_id": p, "origin_id": u, "destination_id": w, "item_id": i, "quantity": f"{qty:.6f}", "decision": "inbound"})
        for key, var in variables["dispatch"].items():
            qty = value(model, var)
            if qty > 1e-7:
                s, p, w, c, i, ft = key
                writer.writerow({"row_type": "dispatch", "scenario_id": s, "period_id": p, "origin_id": w, "clinic_id": c, "item_id": i, "fleet_type": ft, "quantity": f"{qty:.6f}", "decision": "dispatch"})
        for s in data["scenarios"]:
            for p in periods:
                for c in data["clinics"]:
                    for i in data["items"]:
                        writer.writerow({"row_type": "expedite", "scenario_id": s, "period_id": p, "clinic_id": c, "item_id": i, "quantity": f"{max(0.0, value(model, variables['expedite'][(s, p, c, i)])):.6f}", "decision": "expedite"})
                        writer.writerow({"row_type": "unmet", "scenario_id": s, "period_id": p, "clinic_id": c, "item_id": i, "quantity": f"{max(0.0, value(model, variables['unmet'][(s, p, c, i)])):.6f}", "decision": "unmet"})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/medical_supply_dro_response_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    model, data, variables = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    status = model.getStatus()
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} and model.getNSols() == 0:
        print(json.dumps({"status": str(status), "solutions": model.getNSols()}))
        return 1
    write_solution(args.output, model, data, variables)
    evaluation = validate_and_score(args.output, args.env_dir)
    payload = {
        "status": str(status),
        "solutions": model.getNSols(),
        "objective": model.getObjVal() if model.getNSols() else None,
        "best_bound": model.getDualbound() if model.getNSols() else None,
        "effective_mip_gap": max(float(args.mip_gap), 0.003),
        "output": str(args.output),
        "evaluation": {k: evaluation.get(k) for k in ("feasible", "objective", "error_count")},
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if evaluation.get("feasible") else 1


if __name__ == "__main__":
    raise SystemExit(main())

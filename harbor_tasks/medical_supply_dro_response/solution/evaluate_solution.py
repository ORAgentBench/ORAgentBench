#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "medical_supply_dro_response"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def flag(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    data = {
        "config": config,
        "periods": {r["period_id"]: r for r in read_csv(data_dir / "periods.csv")},
        "items": {r["item_id"]: r for r in read_csv(data_dir / "items.csv")},
        "warehouses": {r["warehouse_id"]: r for r in read_csv(data_dir / "warehouses.csv")},
        "suppliers": {r["supplier_id"]: r for r in read_csv(data_dir / "suppliers.csv")},
        "clinics": {r["clinic_id"]: r for r in read_csv(data_dir / "clinics.csv")},
        "scenarios": {r["scenario_id"]: r for r in read_csv(data_dir / "scenarios.csv")},
        "fleets": {r["fleet_type"]: r for r in read_csv(data_dir / "fleet_types.csv")},
    }
    data["supplier_item_capacity"] = {(r["supplier_id"], r["item_id"]): r for r in read_csv(data_dir / "supplier_item_capacity.csv")}
    data["supplier_lanes"] = {(r["supplier_id"], r["warehouse_id"]): r for r in read_csv(data_dir / "supplier_warehouse_lanes.csv")}
    data["clinic_lanes"] = {(r["warehouse_id"], r["clinic_id"]): r for r in read_csv(data_dir / "warehouse_clinic_lanes.csv")}
    data["warehouse_fleet"] = {(r["warehouse_id"], r["period_id"], r["fleet_type"]): r for r in read_csv(data_dir / "warehouse_fleet.csv")}
    data["demands"] = {(r["scenario_id"], r["period_id"], r["clinic_id"], r["item_id"]): f(r, "demand") for r in read_csv(data_dir / "scenario_period_demands.csv")}
    data["service_targets"] = {(r["priority_class"], r["item_id"], r["period_id"]): f(r, "cumulative_fraction_of_final_floor") for r in read_csv(data_dir / "service_targets.csv")}
    data["supplier_availability"] = {(r["scenario_id"], r["period_id"], r["supplier_id"]): r for r in read_csv(data_dir / "scenario_period_supplier_availability.csv")}
    data["warehouse_availability"] = {(r["scenario_id"], r["period_id"], r["warehouse_id"]): r for r in read_csv(data_dir / "scenario_period_warehouse_availability.csv")}
    data["supplier_lane_impacts"] = {(r["scenario_id"], r["period_id"], r["supplier_id"], r["warehouse_id"]): r for r in read_csv(data_dir / "scenario_period_supplier_lane_impacts.csv")}
    data["road_impacts"] = {(r["scenario_id"], r["period_id"], r["warehouse_id"], r["clinic_id"]): r for r in read_csv(data_dir / "scenario_period_road_impacts.csv")}
    data["expedite_caps"] = {(r["scenario_id"], r["item_id"]): f(r, "max_expedite") for r in read_csv(data_dir / "scenario_expedite_caps.csv")}
    return data


def ordered_periods(data: dict[str, Any]) -> list[str]:
    return sorted(data["periods"], key=lambda p: f(data["periods"][p], "start_hour"))


def parse_quantity(text: str, line_no: int, errors: list[str]) -> float:
    if text == "":
        errors.append(f"Line {line_no}: quantity is required")
        return 0.0
    try:
        value = float(text)
    except Exception:
        errors.append(f"Line {line_no}: quantity must be numeric")
        return 0.0
    if not math.isfinite(value):
        errors.append(f"Line {line_no}: quantity must be finite")
        return 0.0
    if value < -EPS:
        errors.append(f"Line {line_no}: quantity must be nonnegative")
    return max(0.0, value)


def priority_multiplier(clinic: dict[str, str]) -> float:
    return {"critical": 1.45, "remote": 1.18, "standard": 1.0}[clinic["priority_class"]]


def service_floor(clinic: dict[str, str], item_id: str) -> float:
    return f(clinic, f"{item_id}_floor")


def fleet_can_dispatch(data: dict[str, Any], fleet_id: str, item_id: str, warehouse_id: str, clinic_id: str, impact: dict[str, str]) -> tuple[bool, str]:
    fleet = data["fleets"][fleet_id]
    item = data["items"][item_id]
    if flag(item, "cold_chain_required") and not flag(fleet, "cold_chain_capable"):
        return False, "cold-chain item requires cold-chain-capable fleet"
    if f(impact, "travel_time_hours") > f(fleet, "max_travel_time_hours") + EPS and not flag(fleet, "airlift_capable"):
        return False, "travel time exceeds fleet operating limit"
    road_class = data["clinic_lanes"][(warehouse_id, clinic_id)]["road_class"]
    badly_disrupted = f(impact, "capacity_multiplier") < 0.42 or road_class in {"coastal", "mountain"} and f(impact, "capacity_multiplier") < 0.62
    if badly_disrupted and not (flag(fleet, "rough_road_capable") or flag(fleet, "airlift_capable")):
        return False, "badly disrupted road requires high-clearance or airlift fleet"
    return True, ""


def cvar_tail(costs: list[tuple[float, float]], alpha: float) -> float:
    if not costs:
        return 0.0
    tail_mass = max(1.0 - alpha, EPS)
    ordered = sorted(costs, key=lambda item: item[0])
    cumulative = 0.0
    tail_total = 0.0
    remaining = tail_mass
    for cost, probability in ordered:
        next_cumulative = cumulative + probability
        if next_cumulative > alpha + EPS:
            mass = min(probability, next_cumulative - alpha, remaining)
            tail_total += mass * cost
            remaining -= mass
            if remaining <= EPS:
                break
        cumulative = next_cumulative
    return tail_total / tail_mass


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    required = ["row_type", "scenario_id", "period_id", "origin_id", "destination_id", "clinic_id", "item_id", "fleet_type", "quantity", "decision"]
    errors: list[str] = []
    open_wh: dict[str, bool] = {}
    active_supplier: dict[str, bool] = {}
    stock: dict[tuple[str, str], float] = {}
    reserve: dict[tuple[str, str], float] = {}
    produce: dict[tuple[str, str, str, str], float] = defaultdict(float)
    inbound: dict[tuple[str, str, str, str, str], float] = defaultdict(float)
    dispatch: dict[tuple[str, str, str, str, str, str], float] = defaultdict(float)
    expedite: dict[tuple[str, str, str, str], float] = {}
    unmet: dict[tuple[str, str, str, str], float] = {}
    seen_exact: set[tuple[str, ...]] = set()

    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return {}, [f"Solution columns must be exactly {required}"]
        for line_no, raw in enumerate(reader, start=2):
            row = {k: (raw.get(k) or "").strip() for k in required}
            if not any(row.values()):
                continue
            row_type = row["row_type"].lower()
            scenario_id = row["scenario_id"]
            period_id = row["period_id"]
            origin_id = row["origin_id"]
            destination_id = row["destination_id"]
            clinic_id = row["clinic_id"]
            item_id = row["item_id"]
            fleet_type = row["fleet_type"]
            quantity_text = row["quantity"]
            decision = row["decision"].lower()

            if row_type == "warehouse":
                if scenario_id or period_id or destination_id or clinic_id or item_id or fleet_type or quantity_text:
                    errors.append(f"Line {line_no}: warehouse rows must leave scenario, period, destination, clinic, item, fleet, and quantity blank")
                if origin_id not in data["warehouses"]:
                    errors.append(f"Line {line_no}: unknown warehouse {origin_id}")
                    continue
                if origin_id in open_wh:
                    errors.append(f"Line {line_no}: duplicate warehouse row for {origin_id}")
                    continue
                if decision not in {"open", "closed"}:
                    errors.append(f"Line {line_no}: warehouse decision must be open or closed")
                    continue
                open_wh[origin_id] = decision == "open"

            elif row_type == "supplier":
                if scenario_id or period_id or destination_id or clinic_id or item_id or fleet_type or quantity_text:
                    errors.append(f"Line {line_no}: supplier rows must leave scenario, period, destination, clinic, item, fleet, and quantity blank")
                if origin_id not in data["suppliers"]:
                    errors.append(f"Line {line_no}: unknown supplier {origin_id}")
                    continue
                if origin_id in active_supplier:
                    errors.append(f"Line {line_no}: duplicate supplier row for {origin_id}")
                    continue
                if decision not in {"active", "inactive"}:
                    errors.append(f"Line {line_no}: supplier decision must be active or inactive")
                    continue
                active_supplier[origin_id] = decision == "active"

            elif row_type in {"stock", "reserve"}:
                if scenario_id or period_id or destination_id or clinic_id or fleet_type:
                    errors.append(f"Line {line_no}: {row_type} rows must leave scenario, period, destination, clinic, and fleet blank")
                if decision != row_type:
                    errors.append(f"Line {line_no}: {row_type} decision must be {row_type}")
                if item_id not in data["items"]:
                    errors.append(f"Line {line_no}: unknown item {item_id}")
                    continue
                if row_type == "stock":
                    if origin_id not in data["warehouses"]:
                        errors.append(f"Line {line_no}: unknown warehouse {origin_id}")
                        continue
                    key = (origin_id, item_id)
                    target = stock
                else:
                    if origin_id not in data["suppliers"]:
                        errors.append(f"Line {line_no}: unknown supplier {origin_id}")
                        continue
                    key = (origin_id, item_id)
                    target = reserve
                if (row_type, *key) in seen_exact:
                    errors.append(f"Line {line_no}: duplicate {row_type} row for {key}")
                    continue
                seen_exact.add((row_type, *key))
                target[key] = parse_quantity(quantity_text, line_no, errors)

            elif row_type == "produce":
                if destination_id or clinic_id or fleet_type:
                    errors.append(f"Line {line_no}: produce rows must leave destination, clinic, and fleet blank")
                if decision != "produce":
                    errors.append(f"Line {line_no}: produce decision must be produce")
                if scenario_id not in data["scenarios"] or period_id not in data["periods"] or origin_id not in data["suppliers"] or item_id not in data["items"]:
                    errors.append(f"Line {line_no}: produce row has unknown scenario, period, supplier, or item")
                    continue
                key = (scenario_id, period_id, origin_id, item_id)
                if (row_type, *key) in seen_exact:
                    errors.append(f"Line {line_no}: duplicate produce row for {key}")
                    continue
                seen_exact.add((row_type, *key))
                produce[key] += parse_quantity(quantity_text, line_no, errors)

            elif row_type == "inbound":
                if clinic_id or fleet_type:
                    errors.append(f"Line {line_no}: inbound rows must leave clinic and fleet blank")
                if decision != "inbound":
                    errors.append(f"Line {line_no}: inbound decision must be inbound")
                if scenario_id not in data["scenarios"] or period_id not in data["periods"] or origin_id not in data["suppliers"] or destination_id not in data["warehouses"] or item_id not in data["items"]:
                    errors.append(f"Line {line_no}: inbound row has unknown scenario, period, supplier, warehouse, or item")
                    continue
                if (origin_id, destination_id) not in data["supplier_lanes"]:
                    errors.append(f"Line {line_no}: unlisted supplier-warehouse lane {origin_id}->{destination_id}")
                    continue
                key = (scenario_id, period_id, origin_id, destination_id, item_id)
                if (row_type, *key) in seen_exact:
                    errors.append(f"Line {line_no}: duplicate inbound row for {key}")
                    continue
                seen_exact.add((row_type, *key))
                inbound[key] += parse_quantity(quantity_text, line_no, errors)

            elif row_type == "dispatch":
                if destination_id:
                    errors.append(f"Line {line_no}: dispatch rows must leave destination_id blank and use clinic_id")
                if decision != "dispatch":
                    errors.append(f"Line {line_no}: dispatch decision must be dispatch")
                if scenario_id not in data["scenarios"] or period_id not in data["periods"] or origin_id not in data["warehouses"] or clinic_id not in data["clinics"] or item_id not in data["items"] or fleet_type not in data["fleets"]:
                    errors.append(f"Line {line_no}: dispatch row has unknown scenario, period, warehouse, clinic, item, or fleet")
                    continue
                if (origin_id, clinic_id) not in data["clinic_lanes"]:
                    errors.append(f"Line {line_no}: unlisted warehouse-clinic lane {origin_id}->{clinic_id}")
                    continue
                impact = data["road_impacts"][(scenario_id, period_id, origin_id, clinic_id)]
                ok, reason = fleet_can_dispatch(data, fleet_type, item_id, origin_id, clinic_id, impact)
                if not ok:
                    errors.append(f"Line {line_no}: invalid fleet for dispatch: {reason}")
                    continue
                key = (scenario_id, period_id, origin_id, clinic_id, item_id, fleet_type)
                if (row_type, *key) in seen_exact:
                    errors.append(f"Line {line_no}: duplicate dispatch row for {key}")
                    continue
                seen_exact.add((row_type, *key))
                dispatch[key] += parse_quantity(quantity_text, line_no, errors)

            elif row_type in {"expedite", "unmet"}:
                if origin_id or destination_id or fleet_type:
                    errors.append(f"Line {line_no}: {row_type} rows must leave origin, destination, and fleet blank")
                if decision != row_type:
                    errors.append(f"Line {line_no}: {row_type} decision must be {row_type}")
                if scenario_id not in data["scenarios"] or period_id not in data["periods"] or clinic_id not in data["clinics"] or item_id not in data["items"]:
                    errors.append(f"Line {line_no}: {row_type} row has unknown scenario, period, clinic, or item")
                    continue
                key = (scenario_id, period_id, clinic_id, item_id)
                target = expedite if row_type == "expedite" else unmet
                if key in target:
                    errors.append(f"Line {line_no}: duplicate {row_type} row for {key}")
                    continue
                target[key] = parse_quantity(quantity_text, line_no, errors)
            else:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")

    for warehouse_id in data["warehouses"]:
        if warehouse_id not in open_wh:
            errors.append(f"Missing warehouse row for {warehouse_id}")
    for supplier_id in data["suppliers"]:
        if supplier_id not in active_supplier:
            errors.append(f"Missing supplier row for {supplier_id}")
    for warehouse_id in data["warehouses"]:
        for item_id in data["items"]:
            if (warehouse_id, item_id) not in stock:
                errors.append(f"Missing stock row for {warehouse_id}/{item_id}")
    for supplier_id in data["suppliers"]:
        for item_id in data["items"]:
            if (supplier_id, item_id) not in reserve:
                errors.append(f"Missing reserve row for {supplier_id}/{item_id}")
    for scenario_id in data["scenarios"]:
        for period_id in data["periods"]:
            for clinic_id in data["clinics"]:
                for item_id in data["items"]:
                    key = (scenario_id, period_id, clinic_id, item_id)
                    if key not in expedite:
                        errors.append(f"Missing expedite row for {key}")
                    if key not in unmet:
                        errors.append(f"Missing unmet row for {key}")

    return {
        "open_wh": open_wh,
        "active_supplier": active_supplier,
        "stock": stock,
        "reserve": reserve,
        "produce": produce,
        "inbound": inbound,
        "dispatch": dispatch,
        "expedite": expedite,
        "unmet": unmet,
    }, errors


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    tol = float(config.get("quantity_tolerance", EPS))
    periods = ordered_periods(data)
    parsed, errors = parse_solution(solution_path, data)
    if errors:
        return {"feasible": False, "errors": errors[:200], "error_count": len(errors)}

    open_wh = parsed["open_wh"]
    active_supplier = parsed["active_supplier"]
    stock = parsed["stock"]
    reserve = parsed["reserve"]
    produce = parsed["produce"]
    inbound = parsed["inbound"]
    dispatch = parsed["dispatch"]
    expedite = parsed["expedite"]
    unmet = parsed["unmet"]

    if sum(open_wh.values()) > int(config["max_open_warehouses"]):
        errors.append("Too many warehouses are open")
    cold_open = sum(1 for w, is_open in open_wh.items() if is_open and flag(data["warehouses"][w], "cold_chain"))
    if cold_open < int(config["min_open_cold_chain_warehouses"]):
        errors.append("Not enough open cold-chain warehouses")
    if sum(active_supplier.values()) < int(config["min_active_suppliers"]):
        errors.append("Not enough active suppliers")

    first_stage_cost = 0.0
    for warehouse_id, row in data["warehouses"].items():
        if open_wh[warehouse_id]:
            first_stage_cost += f(row, "open_cost")
        storage = 0.0
        for item_id, item in data["items"].items():
            qty = stock[(warehouse_id, item_id)]
            if not open_wh[warehouse_id] and qty > tol:
                errors.append(f"Closed warehouse {warehouse_id} holds stock")
            if qty > f(item, "max_stock_per_warehouse") * (1 if open_wh[warehouse_id] else 0) + tol:
                errors.append(f"Stock exceeds item warehouse limit for {warehouse_id}/{item_id}")
            if flag(item, "cold_chain_required") and not flag(row, "cold_chain") and qty > tol:
                errors.append(f"Cold-chain item {item_id} stocked at non-cold warehouse {warehouse_id}")
            storage += f(item, "unit_volume") * qty
            first_stage_cost += f(item, "preposition_cost") * qty
        if storage > f(row, "storage_capacity") * (1 if open_wh[warehouse_id] else 0) + tol:
            errors.append(f"Initial stock exceeds storage at {warehouse_id}")

    for supplier_id, supplier in data["suppliers"].items():
        if active_supplier[supplier_id]:
            first_stage_cost += f(supplier, "activation_cost")
        hours = 0.0
        for item_id, item in data["items"].items():
            cap_row = data["supplier_item_capacity"][(supplier_id, item_id)]
            qty = reserve[(supplier_id, item_id)]
            if qty > f(cap_row, "max_reserved_capacity") * (1 if active_supplier[supplier_id] else 0) + tol:
                errors.append(f"Reserved capacity exceeds compatibility limit for {supplier_id}/{item_id}")
            if flag(item, "cold_chain_required") and not flag(supplier, "cold_chain_certified") and qty > tol:
                errors.append(f"Cold-chain item {item_id} reserved at uncertified supplier {supplier_id}")
            hours += f(cap_row, "labor_hours_per_unit") * qty
            first_stage_cost += f(item, "capacity_reserve_cost") * qty
        if hours > f(supplier, "line_hours") * (1 if active_supplier[supplier_id] else 0) + tol:
            errors.append(f"Reserved capacity exceeds line-hours at {supplier_id}")

    if first_stage_cost > float(config["planning_budget"]) + tol:
        errors.append("First-stage activation, stock, and reserve cost exceeds planning budget")

    scenario_costs: dict[str, float] = {}
    for scenario_id, scenario in data["scenarios"].items():
        scenario_cost = 0.0
        inv = {(w, i): stock[(w, i)] for w in data["warehouses"] for i in data["items"]}
        inbound_history: dict[tuple[str, str, str], float] = defaultdict(float)
        dispatched_history: dict[tuple[str, str, str], list[float]] = defaultdict(list)
        cumulative_served = {(c, i): 0.0 for c in data["clinics"] for i in data["items"]}
        cumulative_demand = {(c, i): 0.0 for c in data["clinics"] for i in data["items"]}
        final_served = defaultdict(float)
        final_demand = defaultdict(float)

        for period_idx, period_id in enumerate(periods):
            period_production_by_supplier = defaultdict(float)
            period_hours_by_supplier = defaultdict(float)
            for supplier_id in data["suppliers"]:
                active_item_runs = 0
                for item_id, item in data["items"].items():
                    qty = produce[(scenario_id, period_id, supplier_id, item_id)]
                    if qty > reserve[(supplier_id, item_id)] * f(data["supplier_availability"][(scenario_id, period_id, supplier_id)], "capacity_multiplier") + tol:
                        errors.append(f"Production exceeds available reserved capacity for {scenario_id}/{period_id}/{supplier_id}/{item_id}")
                    cap_row = data["supplier_item_capacity"][(supplier_id, item_id)]
                    if qty > tol:
                        active_item_runs += 1
                        if qty + tol < f(cap_row, "min_batch_quantity"):
                            errors.append(f"Production run below minimum batch for {scenario_id}/{period_id}/{supplier_id}/{item_id}")
                        period_hours_by_supplier[supplier_id] += f(cap_row, "setup_hours")
                        scenario_cost += f(cap_row, "setup_cost")
                    period_hours_by_supplier[supplier_id] += f(cap_row, "labor_hours_per_unit") * qty
                    period_production_by_supplier[(supplier_id, item_id)] += qty
                    scenario_cost += f(item, "production_cost") * qty
                if active_item_runs > int(float(data["suppliers"][supplier_id]["max_daily_item_setups"])):
                    errors.append(f"Too many supplier item setups for {scenario_id}/{period_id}/{supplier_id}")
                if period_hours_by_supplier[supplier_id] > f(data["suppliers"][supplier_id], "line_hours") * f(data["supplier_availability"][(scenario_id, period_id, supplier_id)], "capacity_multiplier") + tol:
                    errors.append(f"Scenario-period production line-hours exceeded at {scenario_id}/{period_id}/{supplier_id}")

            inbound_by_supplier_item = defaultdict(float)
            inbound_by_wh_item = defaultdict(float)
            for (s, p, supplier_id, warehouse_id, item_id), qty in inbound.items():
                if s != scenario_id or p != period_id or qty <= tol:
                    continue
                lane = data["supplier_lanes"][(supplier_id, warehouse_id)]
                impact = data["supplier_lane_impacts"][(scenario_id, period_id, supplier_id, warehouse_id)]
                if flag(data["items"][item_id], "cold_chain_required") and not flag(lane, "cold_chain_supported"):
                    errors.append(f"Cold-chain inbound uses unsupported lane {supplier_id}->{warehouse_id}")
                lane_total = sum(f(data["items"][i], "load_factor") * q for (ss, pp, uu, ww, i), q in inbound.items() if ss == scenario_id and pp == period_id and uu == supplier_id and ww == warehouse_id)
                if lane_total > f(lane, "base_capacity") * f(impact, "capacity_multiplier") + tol:
                    errors.append(f"Supplier-warehouse lane capacity exceeded for {scenario_id}/{period_id}/{supplier_id}->{warehouse_id}")
                inbound_by_supplier_item[(supplier_id, item_id)] += qty
                inbound_by_wh_item[(warehouse_id, item_id)] += qty
                scenario_cost += f(data["items"][item_id], "load_factor") * f(lane, "transport_cost_per_load") * f(impact, "cost_multiplier") * qty
            for key, qty in inbound_by_supplier_item.items():
                if qty > period_production_by_supplier[key] + tol:
                    errors.append(f"Inbound exceeds production for {scenario_id}/{period_id}/{key[0]}/{key[1]}")
            for warehouse_id in data["warehouses"]:
                for item_id in data["items"]:
                    inbound_history[(warehouse_id, item_id, period_id)] = inbound_by_wh_item[(warehouse_id, item_id)]

            dispatch_by_wh_item = defaultdict(float)
            dispatch_load_by_wh = defaultdict(float)
            dispatch_load_by_lane = defaultdict(float)
            dispatch_load_by_fleet = defaultdict(float)
            receiving_load_by_clinic = defaultdict(float)
            cold_receiving_by_clinic = defaultdict(float)
            served_by_clinic_item = defaultdict(float)
            for (s, p, warehouse_id, clinic_id, item_id, fleet_id), qty in dispatch.items():
                if s != scenario_id or p != period_id or qty <= tol:
                    continue
                item = data["items"][item_id]
                lane = data["clinic_lanes"][(warehouse_id, clinic_id)]
                impact = data["road_impacts"][(scenario_id, period_id, warehouse_id, clinic_id)]
                load = f(item, "load_factor") * qty
                dispatch_by_wh_item[(warehouse_id, item_id)] += qty
                dispatch_load_by_wh[warehouse_id] += load
                dispatch_load_by_lane[(warehouse_id, clinic_id)] += load
                dispatch_load_by_fleet[(warehouse_id, fleet_id)] += load
                receiving_load_by_clinic[clinic_id] += load
                if flag(item, "cold_chain_required"):
                    cold_receiving_by_clinic[clinic_id] += qty
                served_by_clinic_item[(clinic_id, item_id)] += qty
                travel_time = f(impact, "travel_time_hours")
                late_hours = max(0.0, travel_time - f(data["clinics"][clinic_id], "target_response_hours"))
                scenario_cost += load * (
                    f(lane, "transport_cost_per_load")
                    + f(impact, "extra_transport_cost_per_load")
                    + late_hours * float(config["late_response_penalty_per_load_hour"]) * f(data["periods"][period_id], "delay_multiplier")
                    + f(data["fleets"][fleet_id], "fixed_trip_cost") / f(data["fleets"][fleet_id], "capacity_load")
                )

            for warehouse_id in data["warehouses"]:
                availability = data["warehouse_availability"][(scenario_id, period_id, warehouse_id)]
                inbound_load = 0.0
                for item_id, item in data["items"].items():
                    return_qty = 0.0
                    if item_id == "oxygen" and period_idx >= int(config["oxygen_return_lag_periods"]):
                        return_qty = float(config["oxygen_return_fraction"]) * dispatched_history[(warehouse_id, item_id, periods[period_idx - int(config["oxygen_return_lag_periods"])])][0]
                    release_lag = int(float(item.get("quality_release_lag_periods", config.get("quality_release_default_lag_periods", 0))))
                    if release_lag <= 0:
                        released_qty = inbound_by_wh_item[(warehouse_id, item_id)]
                        quarantined_qty = 0.0
                    else:
                        released_qty = (
                            inbound_history[(warehouse_id, item_id, periods[period_idx - release_lag])]
                            if period_idx >= release_lag
                            else 0.0
                        )
                        quarantine_start = max(0, period_idx - release_lag + 1)
                        quarantined_qty = sum(
                            inbound_history[(warehouse_id, item_id, periods[idx])]
                            for idx in range(quarantine_start, period_idx + 1)
                        )
                    inv[(warehouse_id, item_id)] += released_qty + return_qty - dispatch_by_wh_item[(warehouse_id, item_id)]
                    if inv[(warehouse_id, item_id)] < -tol:
                        errors.append(f"Negative inventory for {scenario_id}/{period_id}/{warehouse_id}/{item_id}")
                    warehouse_qty = max(0.0, inv[(warehouse_id, item_id)]) + quarantined_qty
                    inbound_load += f(item, "unit_volume") * warehouse_qty
                    scenario_cost += f(item, "holding_cost") * warehouse_qty
                    dispatched_history[(warehouse_id, item_id, period_id)] = [dispatch_by_wh_item[(warehouse_id, item_id)]]
                if inbound_load > f(data["warehouses"][warehouse_id], "storage_capacity") * f(availability, "storage_multiplier") + tol:
                    errors.append(f"Warehouse storage exceeded for {scenario_id}/{period_id}/{warehouse_id}")
                if dispatch_load_by_wh[warehouse_id] > f(data["warehouses"][warehouse_id], "outbound_capacity") * f(availability, "outbound_multiplier") + tol:
                    errors.append(f"Warehouse outbound capacity exceeded for {scenario_id}/{period_id}/{warehouse_id}")
                for fleet_id, fleet in data["fleets"].items():
                    key = (warehouse_id, period_id, fleet_id)
                    available = f(data["warehouse_fleet"][key], "available_trips") * f(fleet, "capacity_load") * f(availability, "outbound_multiplier")
                    if dispatch_load_by_fleet[(warehouse_id, fleet_id)] > available + tol:
                        errors.append(f"Fleet capacity exceeded for {scenario_id}/{period_id}/{warehouse_id}/{fleet_id}")

            for (warehouse_id, clinic_id), lane in data["clinic_lanes"].items():
                impact = data["road_impacts"][(scenario_id, period_id, warehouse_id, clinic_id)]
                if dispatch_load_by_lane[(warehouse_id, clinic_id)] > f(lane, "base_capacity") * f(impact, "capacity_multiplier") + tol:
                    errors.append(f"Warehouse-clinic lane capacity exceeded for {scenario_id}/{period_id}/{warehouse_id}->{clinic_id}")

            expedite_by_item = defaultdict(float)
            for clinic_id, clinic in data["clinics"].items():
                if receiving_load_by_clinic[clinic_id] > f(clinic, "receiving_capacity") + tol:
                    errors.append(f"Clinic receiving capacity exceeded for {scenario_id}/{period_id}/{clinic_id}")
                for item_id, item in data["items"].items():
                    demand = data["demands"][(scenario_id, period_id, clinic_id, item_id)]
                    exp = expedite[(scenario_id, period_id, clinic_id, item_id)]
                    miss = unmet[(scenario_id, period_id, clinic_id, item_id)]
                    served = served_by_clinic_item[(clinic_id, item_id)] + exp
                    if abs(served + miss - demand) > 1e-4 * max(1.0, demand):
                        errors.append(f"Demand balance mismatch for {scenario_id}/{period_id}/{clinic_id}/{item_id}")
                    if exp > demand * f(clinic, "local_procure_fraction") + tol:
                        errors.append(f"Local emergency purchase fraction exceeded for {scenario_id}/{period_id}/{clinic_id}/{item_id}")
                    expedite_by_item[item_id] += exp
                    cumulative_served[(clinic_id, item_id)] += served
                    cumulative_demand[(clinic_id, item_id)] += demand
                    final_served[(clinic_id, item_id)] += served
                    final_demand[(clinic_id, item_id)] += demand
                    target = cumulative_demand[(clinic_id, item_id)] * service_floor(clinic, item_id) * data["service_targets"][(clinic["priority_class"], item_id, period_id)]
                    if cumulative_served[(clinic_id, item_id)] + tol < target:
                        errors.append(f"Cumulative service target missed for {scenario_id}/{period_id}/{clinic_id}/{item_id}")
                    if flag(item, "cold_chain_required"):
                        cold_receiving_by_clinic[clinic_id] += exp
                    scenario_cost += f(item, "expedite_cost") * exp
                    scenario_cost += f(item, "shortage_penalty") * priority_multiplier(clinic) * miss
                if cold_receiving_by_clinic[clinic_id] > f(clinic, "cold_storage_capacity") + tol:
                    errors.append(f"Clinic cold storage exceeded for {scenario_id}/{period_id}/{clinic_id}")

            for item_id, exp_total in expedite_by_item.items():
                if exp_total > data["expedite_caps"][(scenario_id, item_id)] + tol:
                    errors.append(f"Scenario expedite cap exceeded for {scenario_id}/{period_id}/{item_id}")

        for item_id in data["items"]:
            critical = [c for c, row in data["clinics"].items() if row["priority_class"] == "critical"]
            others = [c for c, row in data["clinics"].items() if row["priority_class"] != "critical"]
            for crit in critical:
                crit_fill = final_served[(crit, item_id)] / max(final_demand[(crit, item_id)], EPS)
                for other in others:
                    other_fill = final_served[(other, item_id)] / max(final_demand[(other, item_id)], EPS)
                    if crit_fill + float(config["fairness_gap"]) + tol < other_fill:
                        errors.append(f"Critical clinic fairness gap violated for {scenario_id}/{item_id}: {crit} vs {other}")

        scenario_costs[scenario_id] = scenario_cost

    if errors:
        return {"feasible": False, "errors": errors[:200], "error_count": len(errors)}

    weighted = sum(f(data["scenarios"][s], "probability") * c for s, c in scenario_costs.items())
    scenario_values = list(scenario_costs.values())
    stress = float(config["ambiguity_radius"]) * (max(scenario_values) - min(scenario_values))
    tail = cvar_tail([(scenario_costs[s], f(data["scenarios"][s], "probability")) for s in data["scenarios"]], float(config["tail_risk_alpha"]))
    objective = first_stage_cost + weighted + stress + float(config["tail_risk_weight"]) * tail
    return {
        "feasible": True,
        "errors": [],
        "error_count": 0,
        "objective": objective,
        "first_stage_cost": first_stage_cost,
        "expected_scenario_cost": weighted,
        "distributional_stress_cost": stress,
        "tail_risk_cost": float(config["tail_risk_weight"]) * tail,
        "scenario_costs": scenario_costs,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = validate_and_score(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

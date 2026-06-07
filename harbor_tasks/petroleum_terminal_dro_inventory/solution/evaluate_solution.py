#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "petroleum_terminal_dro_inventory"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6
REQUIRED_COLUMNS = [
    "row_type",
    "scenario_id",
    "period_id",
    "origin_id",
    "destination_id",
    "product_id",
    "quantity",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open(encoding="utf-8") as fobj:
        config = json.load(fobj)
    data: dict[str, Any] = {
        "config": config,
        "products": {r["product_id"]: r for r in read_csv(data_dir / "products.csv")},
        "periods": {r["period_id"]: r for r in read_csv(data_dir / "periods.csv")},
        "terminals": {r["terminal_id"]: r for r in read_csv(data_dir / "terminals.csv")},
        "depots": {r["depot_id"]: r for r in read_csv(data_dir / "depots.csv")},
        "stations": {r["station_id"]: r for r in read_csv(data_dir / "stations.csv")},
        "scenarios": {r["scenario_id"]: r for r in read_csv(data_dir / "scenarios.csv")},
    }
    data["station_tanks"] = {
        (r["station_id"], r["product_id"]): r for r in read_csv(data_dir / "station_tanks.csv")
    }
    data["terminal_capacity"] = {
        (r["period_id"], r["terminal_id"], r["product_id"]): r
        for r in read_csv(data_dir / "terminal_product_capacity.csv")
    }
    data["depot_fleet"] = {
        (r["depot_id"], r["period_id"]): r for r in read_csv(data_dir / "depot_fleet.csv")
    }
    data["depot_product_shift_capacity"] = {
        (r["depot_id"], r["period_id"], r["product_id"]): f(r, "max_product_outbound_kl")
        for r in read_csv(data_dir / "depot_product_shift_capacity.csv")
    }
    data["terminal_lanes"] = {
        (r["terminal_id"], r["depot_id"], r["product_id"]): r
        for r in read_csv(data_dir / "terminal_depot_lanes.csv")
    }
    data["terminal_commitments"] = {
        (r["period_id"], r["terminal_id"], r["depot_id"], r["product_id"]): f(r, "minimum_commitment_kl")
        for r in read_csv(data_dir / "terminal_depot_commitments.csv")
    }
    data["station_lanes"] = {
        (r["depot_id"], r["station_id"], r["product_id"]): r
        for r in read_csv(data_dir / "depot_station_lanes.csv")
    }
    data["demands"] = {
        (r["scenario_id"], r["period_id"], r["station_id"], r["product_id"]): f(r, "demand_kl")
        for r in read_csv(data_dir / "scenario_demands.csv")
    }
    data["terminal_multipliers"] = {
        (r["scenario_id"], r["period_id"], r["terminal_id"], r["product_id"]): f(r, "capacity_multiplier")
        for r in read_csv(data_dir / "scenario_terminal_capacity.csv")
    }
    data["lane_impacts"] = {
        (r["scenario_id"], r["period_id"], r["depot_id"], r["station_id"], r["product_id"]): f(r, "capacity_multiplier")
        for r in read_csv(data_dir / "scenario_lane_impacts.csv")
    }
    data["emergency_caps"] = {
        (r["scenario_id"], r["product_id"]): f(r, "max_emergency_kl")
        for r in read_csv(data_dir / "scenario_emergency_caps.csv")
    }
    return data


def periods(data: dict[str, Any]) -> list[str]:
    return sorted(data["periods"], key=lambda pid: int(float(data["periods"][pid]["day_index"])))


def scenario_probability(data: dict[str, Any], scenario_id: str) -> float:
    return f(data["scenarios"][scenario_id], "probability")


def parse_quantity(text: str, line_no: int, errors: list[str]) -> float:
    if text == "":
        errors.append(f"Line {line_no}: quantity is required")
        return 0.0
    try:
        value = float(text)
    except ValueError:
        errors.append(f"Line {line_no}: quantity must be numeric")
        return 0.0
    if not math.isfinite(value):
        errors.append(f"Line {line_no}: quantity must be finite")
        return 0.0
    if value < -EPS:
        errors.append(f"Line {line_no}: quantity must be nonnegative")
    return max(0.0, value)


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    inbound: dict[tuple[str, str, str, str], float] = defaultdict(float)
    delivery: dict[tuple[str, str, str, str, str], float] = defaultdict(float)
    emergency: dict[tuple[str, str, str, str], float] = defaultdict(float)
    seen: set[tuple[str, ...]] = set()

    with solution_path.open(newline="", encoding="utf-8") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, raw in enumerate(reader, start=2):
            row = {k: (raw.get(k) or "").strip() for k in REQUIRED_COLUMNS}
            if not any(row.values()):
                continue
            row_type = row["row_type"].lower()
            scenario_id = row["scenario_id"]
            period_id = row["period_id"]
            origin_id = row["origin_id"]
            destination_id = row["destination_id"]
            product_id = row["product_id"]
            quantity = parse_quantity(row["quantity"], line_no, errors)
            if period_id not in data["periods"]:
                errors.append(f"Line {line_no}: unknown period {period_id}")
            if product_id not in data["products"]:
                errors.append(f"Line {line_no}: unknown product {product_id}")
            exact = (row_type, scenario_id, period_id, origin_id, destination_id, product_id)
            if exact in seen:
                errors.append(f"Line {line_no}: duplicate movement row {exact}")
                continue
            seen.add(exact)

            if row_type == "inbound":
                if scenario_id:
                    errors.append(f"Line {line_no}: inbound rows must leave scenario_id blank")
                if origin_id not in data["terminals"]:
                    errors.append(f"Line {line_no}: unknown terminal {origin_id}")
                if destination_id not in data["depots"]:
                    errors.append(f"Line {line_no}: unknown depot {destination_id}")
                if (origin_id, destination_id, product_id) not in data["terminal_lanes"]:
                    errors.append(f"Line {line_no}: inbound lane is not available")
                    continue
                inbound[(period_id, origin_id, destination_id, product_id)] += quantity
            elif row_type == "delivery":
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario {scenario_id}")
                if origin_id not in data["depots"]:
                    errors.append(f"Line {line_no}: unknown depot {origin_id}")
                if destination_id not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown station {destination_id}")
                if (origin_id, destination_id, product_id) not in data["station_lanes"]:
                    errors.append(f"Line {line_no}: depot-station product lane is not available")
                    continue
                delivery[(scenario_id, period_id, origin_id, destination_id, product_id)] += quantity
            elif row_type == "emergency":
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario {scenario_id}")
                if origin_id != "EMERGENCY":
                    errors.append(f"Line {line_no}: emergency rows must use origin_id EMERGENCY")
                if destination_id not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown station {destination_id}")
                tank = data["station_tanks"].get((destination_id, product_id))
                if tank is None or f(tank, "tank_capacity_kl") <= EPS:
                    errors.append(f"Line {line_no}: emergency destination cannot receive this product")
                    continue
                emergency[(scenario_id, period_id, destination_id, product_id)] += quantity
            else:
                errors.append(f"Line {line_no}: row_type must be inbound, delivery, or emergency")

    return {"inbound": inbound, "delivery": delivery, "emergency": emergency}, errors


def robust_terminal_capacity(data: dict[str, Any], period_id: str, terminal_id: str, product_id: str) -> float:
    nominal = f(data["terminal_capacity"][(period_id, terminal_id, product_id)], "max_load_kl")
    multiplier = min(
        data["terminal_multipliers"][(sid, period_id, terminal_id, product_id)]
        for sid in data["scenarios"]
    )
    return nominal * multiplier


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    parsed, errors = parse_solution(solution_path, data)
    if errors:
        return {"feasible": False, "errors": errors, "error_count": len(errors)}

    inbound = parsed["inbound"]
    delivery = parsed["delivery"]
    emergency = parsed["emergency"]
    regular_cost = 0.0

    for period_id in periods(data):
        for terminal_id in data["terminals"]:
            for product_id in data["products"]:
                loaded = sum(
                    inbound.get((period_id, terminal_id, depot_id, product_id), 0.0)
                    for depot_id in data["depots"]
                )
                cap = robust_terminal_capacity(data, period_id, terminal_id, product_id)
                if loaded > cap + EPS:
                    errors.append(
                        f"{period_id} {terminal_id} {product_id}: inbound {loaded:.3f} exceeds robust terminal loadable capacity {cap:.3f}"
                    )
        for key, qty in inbound.items():
            p, terminal_id, depot_id, product_id = key
            if p != period_id or qty <= EPS:
                continue
            lane = data["terminal_lanes"][(terminal_id, depot_id, product_id)]
            if qty > f(lane, "max_daily_kl") + EPS:
                errors.append(f"{period_id} {terminal_id}->{depot_id} {product_id}: inbound lane limit exceeded")
            product = data["products"][product_id]
            regular_cost += qty * (f(lane, "cost_per_kl") + f(lane, "carbon_kg_per_kl") * f(product, "carbon_cost_per_kg"))
        for key, min_commitment in data["terminal_commitments"].items():
            p, terminal_id, depot_id, product_id = key
            if p != period_id:
                continue
            qty = inbound.get((period_id, terminal_id, depot_id, product_id), 0.0)
            if qty + EPS < min_commitment:
                errors.append(
                    f"{period_id} {terminal_id}->{depot_id} {product_id}: inbound {qty:.3f} is below take-or-pay commitment {min_commitment:.3f}"
                )

    scenario_costs: dict[str, float] = {}
    scenario_shortage: dict[str, float] = {}
    scenario_emergency: dict[str, float] = {}
    scenario_active_stops: dict[str, int] = {}
    scenario_product_emergency: dict[tuple[str, str], float] = {}

    for scenario_id in data["scenarios"]:
        depot_inv = {
            (depot_id, product_id): f(row, f"initial_{product_id}")
            for depot_id, row in data["depots"].items()
            for product_id in data["products"]
        }
        station_inv = {
            (station_id, product_id): f(tank, "initial_inventory_kl")
            for (station_id, product_id), tank in data["station_tanks"].items()
        }
        sc_cost = 0.0
        sc_shortage = 0.0
        sc_emergency = 0.0
        sc_stops = 0

        for period_id in periods(data):
            for depot_id in data["depots"]:
                fleet = data["depot_fleet"][(depot_id, period_id)]
                outbound = 0.0
                active_pairs = 0
                for station_id in data["stations"]:
                    pair_qty = sum(
                        delivery.get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        for product_id in data["products"]
                    )
                    if pair_qty > EPS:
                        active_pairs += 1
                        sc_stops += 1
                        sc_cost += f(data["config"], "active_stop_cost")
                        if pair_qty > f(data["config"], "max_kl_per_active_stop") + EPS:
                            errors.append(f"{scenario_id} {period_id} {depot_id}->{station_id}: active stop volume exceeded")
                    outbound += pair_qty
                if outbound > f(fleet, "max_outbound_kl") + EPS:
                    errors.append(f"{scenario_id} {period_id} {depot_id}: depot outbound tanker capacity exceeded")
                if active_pairs > int(float(fleet["max_active_stops"])):
                    errors.append(f"{scenario_id} {period_id} {depot_id}: active stop limit exceeded")
                for product_id in data["products"]:
                    product_outbound = sum(
                        delivery.get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        for station_id in data["stations"]
                    )
                    shift_cap = data["depot_product_shift_capacity"][(depot_id, period_id, product_id)]
                    if product_outbound > shift_cap + EPS:
                        errors.append(
                            f"{scenario_id} {period_id} {depot_id} {product_id}: product loading shift capacity exceeded"
                        )

            for product_id in data["products"]:
                used_emergency = sum(
                    emergency.get((scenario_id, period_id, station_id, product_id), 0.0)
                    for station_id in data["stations"]
                )
                scenario_product_emergency[(scenario_id, product_id)] = (
                    scenario_product_emergency.get((scenario_id, product_id), 0.0) + used_emergency
                )

            for depot_id, depot_row in data["depots"].items():
                for product_id in data["products"]:
                    inbound_qty = sum(
                        inbound.get((period_id, terminal_id, depot_id, product_id), 0.0)
                        for terminal_id in data["terminals"]
                    )
                    outbound_qty = 0.0
                    for station_id in data["stations"]:
                        qty = delivery.get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        if qty <= EPS:
                            continue
                        lane = data["station_lanes"][(depot_id, station_id, product_id)]
                        impact = data["lane_impacts"][(scenario_id, period_id, depot_id, station_id, product_id)]
                        if qty > f(lane, "max_daily_kl") * impact + EPS:
                            errors.append(f"{scenario_id} {period_id} {depot_id}->{station_id} {product_id}: disrupted route capacity exceeded")
                        outbound_qty += qty
                        product = data["products"][product_id]
                        sc_cost += qty * (f(lane, "cost_per_kl") + f(lane, "carbon_kg_per_kl") * f(product, "carbon_cost_per_kg"))
                    depot_inv[(depot_id, product_id)] += inbound_qty - outbound_qty
                    if depot_inv[(depot_id, product_id)] < -EPS:
                        errors.append(f"{scenario_id} {period_id} {depot_id} {product_id}: depot inventory is negative")
                    if depot_inv[(depot_id, product_id)] > f(depot_row, f"cap_{product_id}") + EPS:
                        errors.append(f"{scenario_id} {period_id} {depot_id} {product_id}: depot tank capacity exceeded")
                    if depot_inv[(depot_id, product_id)] + EPS < f(depot_row, f"reserve_{product_id}"):
                        errors.append(f"{scenario_id} {period_id} {depot_id} {product_id}: depot reserve violated")
                    sc_cost += max(0.0, depot_inv[(depot_id, product_id)]) * f(data["products"][product_id], "holding_cost_depot_per_kl_day")

            for station_id in data["stations"]:
                for product_id in data["products"]:
                    tank = data["station_tanks"][(station_id, product_id)]
                    if f(tank, "tank_capacity_kl") <= EPS:
                        continue
                    received = sum(
                        delivery.get((scenario_id, period_id, depot_id, station_id, product_id), 0.0)
                        for depot_id in data["depots"]
                    )
                    em_qty = emergency.get((scenario_id, period_id, station_id, product_id), 0.0)
                    demand = data["demands"][(scenario_id, period_id, station_id, product_id)]
                    available = station_inv[(station_id, product_id)] + received + em_qty
                    shortage = max(0.0, demand - available)
                    served = demand - shortage
                    if served + EPS < f(tank, "daily_service_floor") * demand:
                        errors.append(f"{scenario_id} {period_id} {station_id} {product_id}: daily service floor violated")
                    ending = available - served
                    if ending > f(tank, "tank_capacity_kl") + EPS:
                        errors.append(f"{scenario_id} {period_id} {station_id} {product_id}: station tank capacity exceeded")
                    if ending + EPS < f(tank, "emergency_reserve_kl"):
                        errors.append(f"{scenario_id} {period_id} {station_id} {product_id}: station reserve violated")
                    station_inv[(station_id, product_id)] = ending
                    product = data["products"][product_id]
                    sc_cost += em_qty * f(product, "emergency_cost_per_kl")
                    sc_cost += shortage * f(product, "shortage_penalty_per_kl")
                    sc_cost += ending * f(product, "holding_cost_station_per_kl_day")
                    sc_shortage += shortage
                    sc_emergency += em_qty

        for product_id in data["products"]:
            cap = data["emergency_caps"][(scenario_id, product_id)]
            used = scenario_product_emergency.get((scenario_id, product_id), 0.0)
            if used > cap + EPS:
                errors.append(f"{scenario_id} {product_id}: emergency spot-market cap exceeded")

        scenario_costs[scenario_id] = sc_cost
        scenario_shortage[scenario_id] = sc_shortage
        scenario_emergency[scenario_id] = sc_emergency
        scenario_active_stops[scenario_id] = sc_stops

    if errors:
        return {"feasible": False, "errors": errors[:100], "error_count": len(errors)}

    expected = sum(scenario_probability(data, sid) * cost for sid, cost in scenario_costs.items())
    worst = max(scenario_costs.values())
    epsilon = float(data["config"]["ambiguity_worst_case_weight"])
    objective = regular_cost + (1.0 - epsilon) * expected + epsilon * worst

    return {
        "feasible": True,
        "errors": [],
        "error_count": 0,
        "objective": objective,
        "total_cost": objective,
        "regular_cost": regular_cost,
        "expected_scenario_cost": expected,
        "worst_scenario_cost": worst,
        "ambiguity_worst_case_weight": epsilon,
        "scenario_costs": scenario_costs,
        "scenario_shortage_kl": scenario_shortage,
        "scenario_emergency_kl": scenario_emergency,
        "scenario_active_stops": scenario_active_stops,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(validate_and_score(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

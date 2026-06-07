#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path


ENV_NAME = "dynamic_cold_chain_vaccine_replanning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["variable", "week", "item", "from", "to", "quantity"]
PRODUCT_VARIABLES = {
    "setup",
    "produce_regular",
    "produce_overtime",
    "ship_plant_dc",
    "ship_dc_customer",
    "transfer_dc",
    "inventory",
    "shortage",
}
ALL_VARIABLES = PRODUCT_VARIABLES | {"emergency_material", "validated_shipper"}
STAGE_START = {"initial": 1, "week2": 2, "week4": 4, "week6": 6}
STAGE_EXECUTE_THROUGH = {"initial": 1, "week2": 3, "week4": 5, "week6": 10}
STATE_FILE = {"week2": "week2_state.json", "week4": "week4_state.json", "week6": "week6_state.json"}
NEXT_STATE_FILE = {"initial": "week2_state.json", "week2": "week4_state.json", "week4": "week6_state.json"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def f(row: dict, key: str, default: float = 0.0) -> float:
    try:
        return float(row.get(key, default))
    except (TypeError, ValueError):
        return default


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    rows = {
        "weeks": read_csv(data_dir / "weeks.csv"),
        "products": read_csv(data_dir / "products.csv"),
        "materials": read_csv(data_dir / "materials.csv"),
        "plants": read_csv(data_dir / "plants.csv"),
        "plant_products": read_csv(data_dir / "plant_products.csv"),
        "warehouses": read_csv(data_dir / "warehouses.csv"),
        "customers": read_csv(data_dir / "customers.csv"),
        "bom": read_csv(data_dir / "bom.csv"),
        "initial_inventory": read_csv(data_dir / "initial_inventory.csv"),
        "safety_stock": read_csv(data_dir / "safety_stock.csv"),
        "demand": read_csv(data_dir / "demand.csv"),
        "material_supply": read_csv(data_dir / "material_supply.csv"),
        "plant_to_dc": read_csv(data_dir / "plant_to_dc_lanes.csv"),
        "dc_to_customer": read_csv(data_dir / "dc_to_customer_lanes.csv"),
        "dc_transfer": read_csv(data_dir / "dc_transfer_lanes.csv"),
        "policies": read_csv(data_dir / "planning_policies.csv"),
    }
    optional_tables = {
        "pipeline_receipts": data_dir / "pipeline_receipts.csv",
        "frozen_commitment_policy": data_dir / "frozen_commitment_policy.csv",
        "validated_shipper_policy": data_dir / "validated_shipper_policy.csv",
    }
    for name, path in optional_tables.items():
        rows[name] = read_csv(path) if path.exists() else []
    current_week = {}
    marker = data_dir / "current_week.json"
    if marker.exists():
        current_week = json.loads(marker.read_text())
    return {
        **rows,
        "current_week": current_week,
        "products_by_id": {r["product_id"]: r for r in rows["products"]},
        "materials_by_id": {r["material_id"]: r for r in rows["materials"]},
        "plants_by_id": {r["plant_id"]: r for r in rows["plants"]},
        "warehouses_by_id": {r["dc_id"]: r for r in rows["warehouses"]},
        "customers_by_id": {r["customer_id"]: r for r in rows["customers"]},
        "plant_products_by_key": {(r["plant_id"], r["product_id"]): r for r in rows["plant_products"]},
        "bom_by_product": group_bom(rows["bom"]),
        "material_supply_by_key": {
            (int(r["week"]), r["plant_id"], r["material_id"]): r for r in rows["material_supply"]
        },
        "demand_by_key": group_demand(rows["demand"]),
        "plant_to_dc_by_key": {(r["plant_id"], r["dc_id"]): r for r in rows["plant_to_dc"]},
        "dc_to_customer_by_key": {(r["dc_id"], r["customer_id"]): r for r in rows["dc_to_customer"]},
        "dc_transfer_by_key": {(r["from_dc"], r["to_dc"]): r for r in rows["dc_transfer"]},
        "safety_by_key": {(r["dc_id"], r["product_id"]): f(r, "safety_stock_tons") for r in rows["safety_stock"]},
        "policy_by_stage": {r["stage"]: r for r in rows["policies"]},
        "pipeline_product_by_key": group_pipeline_product(rows["pipeline_receipts"]),
        "pipeline_material_by_key": group_pipeline_material(rows["pipeline_receipts"]),
    }


def group_bom(rows: list[dict[str, str]]) -> dict[str, dict[str, float]]:
    grouped: dict[str, dict[str, float]] = defaultdict(dict)
    for row in rows:
        grouped[row["product_id"]][row["material_id"]] = f(row, "tons_material_per_ton_product")
    return dict(grouped)


def group_demand(rows: list[dict[str, str]]) -> dict[tuple[int, str, str], float]:
    demand: dict[tuple[int, str, str], float] = defaultdict(float)
    for row in rows:
        demand[(int(row["week"]), row["customer_id"], row["product_id"])] += f(row, "demand_tons")
    return dict(demand)


def group_pipeline_product(rows: list[dict[str, str]]) -> dict[tuple[int, str, str], float]:
    grouped: dict[tuple[int, str, str], float] = defaultdict(float)
    for row in rows:
        if row.get("receipt_type") == "product":
            grouped[(int(row["week"]), row["to"], row["item"])] += f(row, "quantity")
    return dict(grouped)


def group_pipeline_material(rows: list[dict[str, str]]) -> dict[tuple[int, str, str], float]:
    grouped: dict[tuple[int, str, str], float] = defaultdict(float)
    for row in rows:
        if row.get("receipt_type") == "material":
            grouped[(int(row["week"]), row["to"], row["item"])] += f(row, "quantity")
    return dict(grouped)


def initial_inventory(data: dict) -> dict[tuple[str, str], float]:
    inv = {}
    for row in data["initial_inventory"]:
        inv[(row["dc_id"], row["product_id"])] = f(row, "initial_inventory_tons")
    return inv


def state_inventory(env_dir: Path, stage: str) -> dict[tuple[str, str], float]:
    if stage == "initial":
        return {}
    path = env_dir / "state" / STATE_FILE[stage]
    if not path.exists():
        raise ValueError(f"Missing carried-forward state file {path}")
    payload = json.loads(path.read_text())
    inv = {}
    for key, value in payload.get("inventory", {}).items():
        dc, product = key.split("|", 1)
        inv[(dc, product)] = float(value)
    return inv


def parse_solution(path: Path) -> tuple[dict[str, dict[tuple, float]], list[str]]:
    buckets: dict[str, dict[tuple, float]] = {name: defaultdict(float) for name in ALL_VARIABLES}
    errors: list[str] = []
    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return buckets, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            var = row["variable"].strip()
            if var not in ALL_VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {var}")
                continue
            try:
                week = int(row["week"])
                qty = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: week and quantity must be numeric")
                continue
            if not math.isfinite(qty):
                errors.append(f"Line {line_no}: non-finite quantity")
                continue
            if qty < -1e-7:
                errors.append(f"Line {line_no}: negative quantity {qty}")
                continue
            if abs(qty) <= 1e-8:
                continue
            item = row["item"].strip()
            src = row["from"].strip()
            dst = row["to"].strip()
            if var in {"setup", "produce_regular", "produce_overtime"}:
                buckets[var][(week, src, item)] += qty
            elif var == "ship_plant_dc":
                buckets[var][(week, src, dst, item)] += qty
            elif var == "ship_dc_customer":
                buckets[var][(week, src, dst, item)] += qty
            elif var == "transfer_dc":
                buckets[var][(week, src, dst, item)] += qty
            elif var == "inventory":
                buckets[var][(week, src, item)] += qty
            elif var == "shortage":
                buckets[var][(week, src, item)] += qty
            elif var == "emergency_material":
                buckets[var][(week, dst, item)] += qty
            elif var == "validated_shipper":
                buckets[var][(week, src, dst, item)] += qty
    return buckets, errors


def all_weeks(data: dict) -> list[int]:
    return sorted(int(row["week"]) for row in data["weeks"])


def next_regional_demand(data: dict, dc: str, product: str, week: int) -> float:
    next_week = week + 1
    dc_region = data["warehouses_by_id"][dc]["region"]
    total = 0.0
    for (w, cust, p), qty in data["demand_by_key"].items():
        if w != next_week or p != product:
            continue
        cust_row = data["customers_by_id"][cust]
        if cust_row["region"] == dc_region:
            total += qty
    return total


def previous_plan(env_dir: Path, stage: str) -> dict[str, dict[tuple, float]] | None:
    if stage == "initial":
        return None
    baseline_by_stage = {
        "week2": "initial_plan.csv",
        "week4": "step2_replan.csv",
        "week6": "step3_replan.csv",
    }
    path = env_dir / "submissions" / baseline_by_stage[stage]
    if not path.exists():
        return None
    buckets, _ = parse_solution(path)
    return buckets


def bucket_value(buckets: dict[str, dict[tuple, float]], name: str, key: tuple) -> float:
    return float(buckets.get(name, {}).get(key, 0.0))


def customer_filter_matches(data: dict, key: tuple, customer_filter: str) -> bool:
    if customer_filter in {"", "all"}:
        return True
    if len(key) < 3:
        return True
    customer_id = key[2]
    segment = data["customers_by_id"].get(customer_id, {}).get("segment", "")
    if customer_filter == "strategic":
        return segment in {"hospital", "public_health"}
    if customer_filter in {"non_strategic", "non_priority"}:
        return segment not in {"hospital", "public_health"}
    if customer_filter == "priority_health":
        return segment in {"hospital", "public_health", "rural"}
    return segment == customer_filter


def frozen_policy_rows(data: dict, stage: str) -> list[dict[str, str]]:
    return [row for row in data["frozen_commitment_policy"] if row.get("stage") == stage]


def enforce_frozen_commitments(data: dict, stage: str, previous: dict, current: dict, errors: list[str]) -> None:
    for policy in frozen_policy_rows(data, stage):
        variable = policy["variable"]
        if variable not in previous or variable not in current:
            continue
        start_week = int(policy["start_week"])
        end_week = int(policy["end_week"])
        min_fraction = f(policy, "minimum_fraction")
        max_fraction = f(policy, "maximum_fraction")
        customer_filter = policy.get("customer_filter", "all")
        for key, prior_qty in previous[variable].items():
            week = int(key[0])
            if week < start_week or week > end_week:
                continue
            if not customer_filter_matches(data, key, customer_filter):
                continue
            now_qty = current[variable].get(key, 0.0)
            if now_qty + 1e-5 < min_fraction * prior_qty:
                errors.append(
                    f"Week {week}: frozen commitment lower bound failed for {variable} {key}; "
                    f"current {now_qty:.6g}, required at least {min_fraction * prior_qty:.6g}"
                )
            if now_qty > max_fraction * prior_qty + 1e-5:
                errors.append(
                    f"Week {week}: frozen commitment upper bound failed for {variable} {key}; "
                    f"current {now_qty:.6g}, allowed at most {max_fraction * prior_qty:.6g}"
                )


def validate_and_score(
    solution_path: Path,
    env_dir: Path = DEFAULT_ENV_DIR,
    stage: str = "initial",
    write_state: bool = True,
) -> dict:
    data = load_data(env_dir)
    if stage not in STAGE_START:
        return {"feasible": False, "errors": [f"Unknown stage {stage}"], "error_count": 1}
    current_marker = data["current_week"].get("stage")
    if stage != "initial" and current_marker and current_marker != stage:
        return {"feasible": False, "errors": [f"current_week.json stage is {current_marker}, expected {stage}"], "error_count": 1}

    try:
        start_inventory = initial_inventory(data) if stage == "initial" else state_inventory(env_dir, stage)
    except ValueError as exc:
        return {"feasible": False, "errors": [str(exc)], "error_count": 1}

    buckets, errors = parse_solution(solution_path)
    start_week = STAGE_START[stage]
    end_week = max(all_weeks(data))
    horizon = list(range(start_week, end_week + 1))
    policy = data["policy_by_stage"][stage]
    reserve_multiplier = f(policy, "reserve_multiplier_next_week_demand")
    material_discount = f(policy, "material_robust_discount", 1.0)
    replan_penalty = f(policy, "replan_change_penalty_per_ton")
    prev = previous_plan(env_dir, stage)

    products = list(data["products_by_id"])
    dcs = list(data["warehouses_by_id"])
    plants = list(data["plants_by_id"])
    customers = list(data["customers_by_id"])

    if stage != "week6" and buckets.get("validated_shipper"):
        errors.append("validated_shipper rows are only allowed after the week 6 outbreak event introduces that variable")

    used_weeks = set()
    for table in buckets.values():
        for key in table:
            used_weeks.add(int(key[0]))
    bad_weeks = sorted(w for w in used_weeks if w < start_week or w > end_week)
    if bad_weeks:
        errors.append(f"{stage} plan contains rows outside allowed weeks {start_week}-{end_week}: {bad_weeks[:8]}")

    objective = 0.0
    inventory = dict(start_inventory)
    state_snapshots: dict[int, dict[tuple[str, str], float]] = {}

    for w in horizon:
        production_total: dict[tuple[str, str], float] = defaultdict(float)
        plant_outbound: dict[tuple[str, str], float] = defaultdict(float)
        material_use: dict[tuple[str, str], float] = defaultdict(float)
        inbound_dc: dict[tuple[str, str], float] = defaultdict(float)
        outbound_dc: dict[tuple[str, str], float] = defaultdict(float)
        transfer_in: dict[tuple[str, str], float] = defaultdict(float)
        transfer_out: dict[tuple[str, str], float] = defaultdict(float)
        demand_served: dict[tuple[str, str], float] = defaultdict(float)

        for plant in plants:
            plant_row = data["plants_by_id"][plant]
            regular_hours = 0.0
            overtime_hours = 0.0
            setup_hours = 0.0
            for product in products:
                cap = data["plant_products_by_key"].get((plant, product))
                reg = bucket_value(buckets, "produce_regular", (w, plant, product))
                ot = bucket_value(buckets, "produce_overtime", (w, plant, product))
                setup = bucket_value(buckets, "setup", (w, plant, product))
                qty = reg + ot
                if qty <= 1e-7 and setup <= 1e-7:
                    continue
                if not cap:
                    errors.append(f"Week {w}: {plant} cannot produce {product}")
                    continue
                if setup < -1e-7 or setup > 1.0 + 1e-6 or abs(setup - round(setup)) > 1e-5:
                    errors.append(f"Week {w}: setup for {plant}/{product} must be binary, got {setup}")
                if qty > 1e-6 and setup < 1.0 - 1e-5:
                    errors.append(f"Week {w}: production of {product} at {plant} requires setup=1")
                if setup > 0.5 and qty + 1e-6 < f(cap, "min_run_tons"):
                    errors.append(f"Week {w}: {plant}/{product} run is below minimum size")
                if qty > f(cap, "max_weekly_tons") * max(setup, 0.0) + 1e-5:
                    errors.append(f"Week {w}: {plant}/{product} exceeds weekly max tied to setup")
                regular_hours += reg / max(f(cap, "tons_per_hour"), 1e-9)
                overtime_hours += ot / max(f(cap, "tons_per_hour"), 1e-9)
                setup_hours += f(cap, "setup_hours") * setup
                production_total[(plant, product)] += qty
                objective += reg * f(cap, "regular_cost_per_ton") + ot * f(cap, "overtime_cost_per_ton")
                objective += setup * f(cap, "setup_cost")
                for material, coef in data["bom_by_product"].get(product, {}).items():
                    material_use[(plant, material)] += qty * coef
            if regular_hours > f(plant_row, "regular_hours") + 1e-5:
                errors.append(f"Week {w}: {plant} regular production hours exceed capacity")
            if overtime_hours > f(plant_row, "overtime_hours") + 1e-5:
                errors.append(f"Week {w}: {plant} overtime hours exceed capacity")
            if setup_hours > f(plant_row, "weekly_setup_team_hours") + 1e-5:
                errors.append(f"Week {w}: {plant} setup-team hours exceed capacity")

        for (plant, material), used in material_use.items():
            row = data["material_supply_by_key"].get((w, plant, material))
            if row is None:
                errors.append(f"Week {w}: missing material supply for {plant}/{material}")
                continue
            emerg = bucket_value(buckets, "emergency_material", (w, plant, material))
            pipeline_material = data["pipeline_material_by_key"].get((w, plant, material), 0.0)
            regular_available = f(row, "regular_available_tons") * material_discount + pipeline_material
            if emerg > f(row, "emergency_cap_tons") + 1e-5:
                errors.append(f"Week {w}: emergency purchase for {plant}/{material} exceeds cap")
            if used > regular_available + emerg + 1e-5:
                errors.append(f"Week {w}: material {material} at {plant} is overused")
            objective += emerg * f(data["materials_by_id"][material], "emergency_unit_cost")

        for (week, plant, dc, product), qty in buckets["ship_plant_dc"].items():
            if week != w:
                continue
            lane = data["plant_to_dc_by_key"].get((plant, dc))
            if not lane:
                errors.append(f"Week {w}: invalid plant-to-DC lane {plant}->{dc}")
                continue
            plant_outbound[(plant, product)] += qty
            inbound_dc[(dc, product)] += qty
            objective += qty * f(lane, "cost_per_ton")
        for (plant, product), qty in plant_outbound.items():
            if qty > production_total[(plant, product)] + 1e-5:
                errors.append(f"Week {w}: shipments from {plant} exceed production of {product}")
        for plant in plants:
            for dc in dcs:
                lane_qty = sum(bucket_value(buckets, "ship_plant_dc", (w, plant, dc, p)) for p in products)
                lane = data["plant_to_dc_by_key"].get((plant, dc))
                if lane and lane_qty > f(lane, "weekly_capacity_tons") + 1e-5:
                    errors.append(f"Week {w}: plant-to-DC lane {plant}->{dc} exceeds capacity")

        for (week, src, dst, product), qty in buckets["transfer_dc"].items():
            if week != w:
                continue
            lane = data["dc_transfer_by_key"].get((src, dst))
            if not lane:
                errors.append(f"Week {w}: invalid DC transfer lane {src}->{dst}")
                continue
            transfer_out[(src, product)] += qty
            transfer_in[(dst, product)] += qty
            objective += qty * f(lane, "cost_per_ton")
        for src in dcs:
            for dst in dcs:
                if src == dst:
                    continue
                lane_qty = sum(bucket_value(buckets, "transfer_dc", (w, src, dst, p)) for p in products)
                lane = data["dc_transfer_by_key"].get((src, dst))
                if lane and lane_qty > f(lane, "weekly_capacity_tons") + 1e-5:
                    errors.append(f"Week {w}: DC transfer lane {src}->{dst} exceeds capacity")

        for (week, dc, customer, product), qty in buckets["ship_dc_customer"].items():
            if week != w:
                continue
            lane = data["dc_to_customer_by_key"].get((dc, customer))
            if not lane:
                errors.append(f"Week {w}: invalid DC-customer lane {dc}->{customer}")
                continue
            outbound_dc[(dc, product)] += qty
            demand_served[(customer, product)] += qty
            objective += qty * f(lane, "cost_per_ton")
            objective += qty * f(data["warehouses_by_id"][dc], "handling_cost_per_ton")
        for dc in dcs:
            for customer in customers:
                lane_qty = sum(bucket_value(buckets, "ship_dc_customer", (w, dc, customer, p)) for p in products)
                lane = data["dc_to_customer_by_key"].get((dc, customer))
                if lane and lane_qty > f(lane, "weekly_capacity_tons") + 1e-5:
                    errors.append(f"Week {w}: DC-customer lane {dc}->{customer} exceeds capacity")

        for customer in customers:
            for product in products:
                demand = data["demand_by_key"].get((w, customer, product), 0.0)
                shortage = bucket_value(buckets, "shortage", (w, customer, product))
                served = demand_served[(customer, product)]
                if abs(served + shortage - demand) > 1e-4:
                    errors.append(f"Week {w}: demand balance mismatch for {customer}/{product}")
                if demand > 1e-7:
                    min_rate = f(data["customers_by_id"][customer], "min_service_rate")
                    if shortage > (1.0 - min_rate) * demand + 1e-5:
                        errors.append(f"Week {w}: service for {customer}/{product} is below requirement")
                    segment = data["customers_by_id"][customer].get("segment", "")
                    penalty_key = "strategic_shortage_penalty_per_ton" if segment in {"hospital", "public_health"} else "shortage_penalty_per_ton"
                    objective += shortage * f(data["products_by_id"][product], penalty_key)

        for dc in dcs:
            total_inv = 0.0
            for product in products:
                start_qty = inventory.get((dc, product), 0.0)
                pipeline_product = data["pipeline_product_by_key"].get((w, dc, product), 0.0)
                end_qty = (
                    start_qty
                    + pipeline_product
                    + inbound_dc[(dc, product)]
                    + transfer_in[(dc, product)]
                    - outbound_dc[(dc, product)]
                    - transfer_out[(dc, product)]
                )
                reported = bucket_value(buckets, "inventory", (w, dc, product))
                if abs(reported - end_qty) > 1e-4:
                    errors.append(f"Week {w}: inventory balance mismatch for {dc}/{product}")
                safety = data["safety_by_key"].get((dc, product), 0.0)
                reserve = reserve_multiplier * next_regional_demand(data, dc, product, w)
                if end_qty + 1e-5 < safety + reserve:
                    errors.append(f"Week {w}: inventory for {dc}/{product} below safety/reserve stock")
                if end_qty < -1e-5:
                    errors.append(f"Week {w}: negative inventory for {dc}/{product}")
                inventory[(dc, product)] = max(0.0, end_qty)
                total_inv += max(0.0, end_qty)
                objective += max(0.0, end_qty) * f(data["products_by_id"][product], "hold_cost_per_ton_week")
            if total_inv > f(data["warehouses_by_id"][dc], "capacity_tons") + 1e-5:
                errors.append(f"Week {w}: {dc} inventory exceeds storage capacity")
        if stage == "week6":
            allowed_shipper_keys = set()
            for pol in data.get("validated_shipper_policy", []):
                if pol.get("stage") != stage:
                    continue
                if not (int(pol["start_week"]) <= w <= int(pol["end_week"])):
                    continue
                dc, customer, product = pol["dc_id"], pol["customer_id"], pol["product_id"]
                allowed_shipper_keys.add((w, dc, customer, product))
                boxes = bucket_value(buckets, "validated_shipper", (w, dc, customer, product))
                if abs(boxes - round(boxes)) > 1e-5:
                    errors.append(f"Week {w}: validated_shipper boxes for {dc}->{customer}/{product} must be integer")
                if boxes > f(pol, "weekly_box_limit") + 1e-5:
                    errors.append(f"Week {w}: validated shipper boxes for {dc}->{customer}/{product} exceed weekly availability")
                shipped = bucket_value(buckets, "ship_dc_customer", (w, dc, customer, product))
                if shipped > boxes * f(pol, "box_capacity_tons") + 1e-5:
                    errors.append(f"Week {w}: outbreak shipment {dc}->{customer}/{product} lacks validated shipper capacity")
                objective += boxes * f(pol, "cost_per_box")
            for key, boxes in buckets.get("validated_shipper", {}).items():
                if int(key[0]) == w and key not in allowed_shipper_keys and boxes > 1e-7:
                    errors.append(f"Week {w}: validated_shipper row {key} is not allowed by validated_shipper_policy.csv")
        state_snapshots[w] = dict(inventory)

    if prev is None and stage != "initial":
        errors.append(f"{stage} replanning is missing the previous plan file needed for change auditing")
    elif prev is not None and replan_penalty > 0:
        enforce_frozen_commitments(data, stage, prev, buckets, errors)
        for var in ("produce_regular", "produce_overtime", "ship_plant_dc", "ship_dc_customer", "transfer_dc"):
            keys = set(prev[var]) | set(buckets[var])
            for key in keys:
                if int(key[0]) in horizon:
                    objective += replan_penalty * abs(prev[var].get(key, 0.0) - buckets[var].get(key, 0.0))

    feasible = len(errors) == 0
    if feasible and write_state and stage in NEXT_STATE_FILE:
        execute_through = STAGE_EXECUTE_THROUGH[stage]
        payload = {
            "stage_completed": stage,
            "executed_through_week": execute_through,
            "inventory": {
                f"{dc}|{product}": round(qty, 6)
                for (dc, product), qty in state_snapshots[execute_through].items()
            },
        }
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / NEXT_STATE_FILE[stage]).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")

    return {
        "feasible": feasible,
        "stage": stage,
        "objective": objective if feasible else None,
        "total_cost": objective if feasible else None,
        "error_count": len(errors),
        "errors": errors[:200],
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_START), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    result = validate_and_score(args.solution, args.env_dir, args.stage, write_state=not args.no_write_state)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

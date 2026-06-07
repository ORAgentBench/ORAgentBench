#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_27_medium"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["variable", "month", "stage", "machine", "product", "channel", "quantity"]
VARIABLES = {"production", "shipment", "setup"}
STAGES = {"A", "B"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def keyed(rows: list[dict[str, str]], keys: tuple[str, ...], table_name: str) -> dict[tuple[str, ...], dict[str, str]]:
    result: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        key = tuple(row[item] for item in keys)
        if key in result:
            raise ValueError(f"{table_name}: duplicate key {key}")
        result[key] = row
    return result


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)
    month_rows = sorted(read_csv(data_dir / "months.csv"), key=lambda r: int(r["period_index"]))
    products = keyed(read_csv(data_dir / "products.csv"), ("product_id",), "products.csv")
    channels = keyed(read_csv(data_dir / "channels.csv"), ("channel_id",), "channels.csv")
    machines = keyed(read_csv(data_dir / "machines.csv"), ("machine_id",), "machines.csv")
    routes = keyed(read_csv(data_dir / "process_routes.csv"), ("stage", "machine_id", "product_id"), "process_routes.csv")
    demand = keyed(read_csv(data_dir / "demand.csv"), ("month", "product_id", "channel_id"), "demand.csv")
    service = keyed(read_csv(data_dir / "channel_service_rules.csv"), ("channel_id", "product_id"), "channel_service_rules.csv")
    setup = keyed(read_csv(data_dir / "setup_rules.csv"), ("product_id",), "setup_rules.csv")
    capacity = keyed(read_csv(data_dir / "machine_month_capacity.csv"), ("month", "machine_id"), "machine_month_capacity.csv")
    bom = keyed(read_csv(data_dir / "material_bom.csv"), ("product_id", "material_id"), "material_bom.csv")
    material_avail = keyed(read_csv(data_dir / "material_availability.csv"), ("month", "material_id"), "material_availability.csv")
    family_limits = keyed(read_csv(data_dir / "family_campaign_limits.csv"), ("month", "product_family"), "family_campaign_limits.csv")
    inventory_policy = keyed(read_csv(data_dir / "finished_goods_inventory_policy.csv"), ("product_id",), "finished_goods_inventory_policy.csv")
    setup_hours = keyed(read_csv(data_dir / "machine_setup_hours.csv"), ("stage", "machine_id", "product_id"), "machine_setup_hours.csv")
    quality_release = keyed(read_csv(data_dir / "quality_release_rules.csv"), ("product_id",), "quality_release_rules.csv")
    route_yields = keyed(read_csv(data_dir / "route_yield_rates.csv"), ("stage", "machine_id", "product_id"), "route_yield_rates.csv")
    campaign_transition = keyed(read_csv(data_dir / "campaign_transition_rules.csv"), ("product_id",), "campaign_transition_rules.csv")
    crew_capacity = keyed(read_csv(data_dir / "setup_crew_capacity.csv"), ("month", "crew_group"), "setup_crew_capacity.csv")

    months = [row["month"] for row in month_rows]
    month_set = set(months)
    product_set = {key[0] for key in products}
    channel_set = {key[0] for key in channels}
    machine_set = {key[0] for key in machines}
    material_set = {row["material_id"] for row in read_csv(data_dir / "materials.csv")}
    for month in months:
        for machine in machine_set:
            if (month, machine) not in capacity:
                raise ValueError(f"Missing capacity for {month}/{machine}")
        for material in material_set:
            if (month, material) not in material_avail:
                raise ValueError(f"Missing material availability for {month}/{material}")
        for product in product_set:
            for channel in channel_set:
                if (month, product, channel) not in demand:
                    raise ValueError(f"Missing demand for {month}/{product}/{channel}")
    return {
        "config": config,
        "months": months,
        "month_pos": {month: i for i, month in enumerate(months)},
        "products": {key[0]: row for key, row in products.items()},
        "channels": {key[0]: row for key, row in channels.items()},
        "machines": {key[0]: row for key, row in machines.items()},
        "routes": routes,
        "demand": demand,
        "service": service,
        "setup_rules": {key[0]: row for key, row in setup.items()},
        "capacity": capacity,
        "bom": bom,
        "materials": material_set,
        "material_avail": material_avail,
        "family_limits": family_limits,
        "inventory_policy": {key[0]: row for key, row in inventory_policy.items()},
        "setup_hours": setup_hours,
        "quality_release": {key[0]: row for key, row in quality_release.items()},
        "route_yields": route_yields,
        "campaign_transition": {key[0]: row for key, row in campaign_transition.items()},
        "crew_capacity": crew_capacity,
        "channel_mix": read_csv(data_dir / "channel_mix_windows.csv"),
        "material_reserves": keyed(
            read_csv(data_dir / "material_reserve_rules.csv"),
            ("month", "material_id"),
            "material_reserve_rules.csv",
        ),
        "contracts": read_csv(data_dir / "contract_commitments.csv"),
        "conflicts": read_csv(data_dir / "product_conflict_rules.csv"),
    }


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def active(value: float, tol: float) -> bool:
    return value > tol


def blank_fields(row: dict[str, str], allowed: set[str]) -> list[str]:
    dims = {"stage", "machine", "product", "channel"}
    return sorted(dim for dim in dims - allowed if row[dim].strip())


def parse_solution(path: Path, data: dict) -> dict:
    buckets: dict[str, DefaultDict[tuple, float]] = {
        variable: defaultdict(float) for variable in VARIABLES
    }
    errors: list[str] = []
    months = set(data["months"])
    products = set(data["products"])
    channels = set(data["channels"])
    machines = set(data["machines"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return {"buckets": buckets, "errors": [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]}
        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            month = row["month"].strip()
            stage = row["stage"].strip()
            machine = row["machine"].strip()
            product = row["product"].strip()
            channel = row["channel"].strip()
            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity is not numeric")
                continue
            if variable not in VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue
            if month not in months:
                errors.append(f"Line {line_no}: unknown month {month}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue
            if variable == "production":
                bad = blank_fields(row, {"stage", "machine", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for production: {bad}")
                    continue
                if stage not in STAGES or machine not in machines or product not in products:
                    errors.append(f"Line {line_no}: unknown production key {stage}/{machine}/{product}")
                    continue
                if active(quantity, 1e-9):
                    buckets["production"][(month, stage, machine, product)] += quantity
            elif variable == "shipment":
                bad = blank_fields(row, {"product", "channel"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for shipment: {bad}")
                    continue
                if product not in products or channel not in channels:
                    errors.append(f"Line {line_no}: unknown shipment key {product}/{channel}")
                    continue
                if active(quantity, 1e-9):
                    buckets["shipment"][(month, product, channel)] += quantity
            elif variable == "setup":
                bad = blank_fields(row, {"product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for setup: {bad}")
                    continue
                if product not in products:
                    errors.append(f"Line {line_no}: unknown setup product {product}")
                    continue
                if active(quantity, 1e-9):
                    buckets["setup"][(month, product)] += quantity
    return {"buckets": buckets, "errors": errors}


def total_shipment(data: dict, buckets: dict, month: str, product: str) -> float:
    return sum(buckets["shipment"][(month, product, channel)] for channel in data["channels"])


def stage_production(data: dict, buckets: dict, month: str, stage: str, product: str) -> float:
    return sum(
        buckets["production"][(month, stage, machine, product)]
        for machine in data["machines"]
        if (stage, machine, product) in data["routes"]
    )


def machine_hours(data: dict, buckets: dict, month: str, machine: str) -> float:
    total = 0.0
    for (stage, route_machine, product), row in data["routes"].items():
        if route_machine == machine:
            total += f(row, "hours_per_unit") * buckets["production"][(month, stage, machine, product)]
    for (stage, setup_machine, product), row in data["setup_hours"].items():
        if setup_machine == machine:
            total += f(row, "setup_hours") * buckets["setup"][(month, product)]
    return total


def completed_units(data: dict, buckets: dict, month: str, product: str) -> float:
    return stage_production(data, buckets, month, "B", product)


def good_completed_units(data: dict, buckets: dict, month: str, product: str) -> float:
    total = 0.0
    for (stage, machine, route_product), row in data["routes"].items():
        if stage == "B" and route_product == product:
            yield_row = data["route_yields"][(stage, machine, product)]
            total += f(yield_row, "good_yield") * buckets["production"][(month, stage, machine, product)]
    return total


def released_units(data: dict, buckets: dict, month: str, product: str) -> float:
    lag = int(float(data["quality_release"][product]["release_lag_months"]))
    source_pos = data["month_pos"][month] - lag
    if source_pos < 0:
        return 0.0
    source_month = data["months"][source_pos]
    return good_completed_units(data, buckets, source_month, product)


def unreleased_good_units(data: dict, buckets: dict, month: str, product: str) -> float:
    lag = int(float(data["quality_release"][product]["release_lag_months"]))
    month_pos = data["month_pos"][month]
    total = 0.0
    for source_pos, source_month in enumerate(data["months"][: month_pos + 1]):
        if source_pos + lag > month_pos:
            total += good_completed_units(data, buckets, source_month, product)
    return total


def inventory_trace(data: dict, buckets: dict, product: str) -> dict[str, float]:
    inventory = f(data["inventory_policy"][product], "initial_inventory")
    trace: dict[str, float] = {}
    for month in data["months"]:
        inventory += released_units(data, buckets, month, product)
        inventory -= total_shipment(data, buckets, month, product)
        trace[month] = inventory
    return trace


def setup_previous_value(data: dict, buckets: dict, month: str, product: str) -> float:
    pos = data["month_pos"][month]
    if pos == 0:
        return f(data["campaign_transition"][product], "initial_active")
    return buckets["setup"][(data["months"][pos - 1], product)]


def setup_start_value(data: dict, buckets: dict, month: str, product: str) -> float:
    return max(0.0, buckets["setup"][(month, product)] - setup_previous_value(data, buckets, month, product))


def setup_continuation_value(data: dict, buckets: dict, month: str, product: str) -> float:
    return 1.0 if active(buckets["setup"][(month, product)], 1e-9) and active(setup_previous_value(data, buckets, month, product), 1e-9) else 0.0


def compute_components(data: dict, buckets: dict) -> dict[str, float]:
    revenue = 0.0
    raw_cost = 0.0
    processing_cost = 0.0
    overtime_cost = 0.0
    setup_cost = 0.0
    holding_cost = 0.0
    restart_cost = 0.0
    for month in data["months"]:
        for product, product_row in data["products"].items():
            shipped = total_shipment(data, buckets, month, product)
            made = completed_units(data, buckets, month, product)
            raw_cost += f(product_row, "raw_material_cost") * made
            holding_cost += f(data["inventory_policy"][product], "holding_cost_per_unit_month") * inventory_trace(data, buckets, product)[month]
            setup_cost += f(data["setup_rules"][product], "setup_cost") * buckets["setup"][(month, product)]
            restart_cost += (
                f(data["campaign_transition"][product], "restart_penalty_cost")
                * setup_start_value(data, buckets, month, product)
            )
            for channel, channel_row in data["channels"].items():
                revenue += f(product_row, "unit_price") * f(channel_row, "price_multiplier") * buckets["shipment"][(month, product, channel)]
        for machine, machine_row in data["machines"].items():
            hours = machine_hours(data, buckets, month, machine)
            cap = data["capacity"][(month, machine)]
            overtime = max(0.0, hours - f(cap, "regular_hours"))
            processing_cost += f(machine_row, "regular_cost_per_hour") * hours
            overtime_cost += f(machine_row, "overtime_premium_per_hour") * overtime
    profit = revenue - raw_cost - processing_cost - overtime_cost - setup_cost - holding_cost - restart_cost
    return {
        "revenue": revenue,
        "raw_material_cost": raw_cost,
        "processing_cost": processing_cost,
        "overtime_cost": overtime_cost,
        "setup_cost": setup_cost,
        "holding_cost": holding_cost,
        "restart_penalty_cost": restart_cost,
        "profit": profit,
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    binary_tol = float(data["config"]["binary_tolerance"])
    parsed = parse_solution(solution_path, data)
    buckets = parsed["buckets"]
    errors: list[str] = list(parsed["errors"])

    for month in data["months"]:
        for product in data["products"]:
            setup = buckets["setup"][(month, product)]
            if not (close(setup, 0.0, binary_tol) or close(setup, 1.0, binary_tol)):
                errors.append(f"{month}/{product}: setup value {setup} is not binary")
            shipped = total_shipment(data, buckets, month, product)
            made = completed_units(data, buckets, month, product)
            for stage in STAGES:
                produced = stage_production(data, buckets, month, stage, product)
                if not close(produced, made, tol):
                    errors.append(f"{month}/{product}/{stage}: production {produced} does not match completed units {made}")
            rule = data["setup_rules"][product]
            if made > f(rule, "max_campaign_units") * setup + tol:
                errors.append(f"{month}/{product}: completed production {made} exceeds setup campaign cap")
            if made + tol < f(rule, "min_campaign_units") * setup:
                errors.append(f"{month}/{product}: active setup below minimum campaign size")

        for key, value in buckets["production"].items():
            month_key, stage, machine, product = key
            if month_key == month and value > tol and (stage, machine, product) not in data["routes"]:
                errors.append(f"{month_key}/{stage}/{machine}/{product}: ineligible process route")

        for machine in data["machines"]:
            hours = machine_hours(data, buckets, month, machine)
            cap = data["capacity"][(month, machine)]
            limit = f(cap, "regular_hours") + f(cap, "overtime_hours")
            if hours > limit + tol:
                errors.append(f"{month}/{machine}: machine hours {hours:.6f} exceed regular+overtime {limit}")

        for material in data["materials"]:
            used = 0.0
            for product in data["products"]:
                if (product, material) in data["bom"]:
                    used += f(data["bom"][(product, material)], "units_per_finished_unit") * completed_units(data, buckets, month, product)
            available = f(data["material_avail"][(month, material)], "available_units")
            if used > available + tol:
                errors.append(f"{month}/{material}: material use {used:.6f} exceeds availability {available}")
            reserve = f(data["material_reserves"][(month, material)], "min_unused_units")
            if available - used + tol < reserve:
                errors.append(
                    f"{month}/{material}: unused material {available - used:.6f} below reserve {reserve}"
                )

        for product in data["products"]:
            for channel in data["channels"]:
                shipped = buckets["shipment"][(month, product, channel)]
                demand = f(data["demand"][(month, product, channel)], "max_demand_units")
                service = f(data["service"][(channel, product)], "min_service_fraction")
                if shipped > demand + tol:
                    errors.append(f"{month}/{product}/{channel}: shipments {shipped} exceed demand {demand}")
                if shipped + tol < service * demand:
                    errors.append(f"{month}/{product}/{channel}: shipments {shipped} below service minimum {service * demand}")

        families = sorted({row["product_family"] for row in data["products"].values()})
        for family in families:
            active_count = sum(
                buckets["setup"][(month, product)]
                for product, row in data["products"].items()
                if row["product_family"] == family
            )
            limit = f(data["family_limits"][(month, family)], "max_active_products")
            if active_count > limit + binary_tol:
                errors.append(f"{month}/{family}: active setups {active_count} exceed family limit {limit}")

    for row in data["contracts"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        months = data["months"][start : end + 1]
        total = sum(buckets["shipment"][(month, row["product_id"], row["channel_id"])] for month in months)
        required = f(row, "min_total_units")
        if total + tol < required:
            errors.append(f"{row['contract_id']}: shipments {total} below commitment {required}")

    for row in data["conflicts"]:
        month = row["month"]
        p1 = row["product_id"]
        p2 = row["conflict_product_id"]
        lhs = buckets["setup"][(month, p1)] + buckets["setup"][(month, p2)]
        limit = f(row, "max_simultaneous_setups")
        if lhs > limit + binary_tol:
            errors.append(f"{month}/{p1}/{p2}: cleaning conflict active setups {lhs} exceed {limit}")

    for product in data["products"]:
        trace = inventory_trace(data, buckets, product)
        policy = data["inventory_policy"][product]
        for month, inventory in trace.items():
            if inventory < -tol:
                errors.append(f"{month}/{product}: ending inventory {inventory:.6f} is negative")
            max_inventory = f(policy, "max_ending_inventory")
            if inventory > max_inventory + tol:
                errors.append(f"{month}/{product}: ending inventory {inventory:.6f} exceeds maximum {max_inventory}")
            max_unreleased = f(data["quality_release"][product], "max_unreleased_good_units")
            unreleased = unreleased_good_units(data, buckets, month, product)
            if unreleased > max_unreleased + tol:
                errors.append(
                    f"{month}/{product}: unreleased good units {unreleased:.6f} exceed release-pipeline cap {max_unreleased}"
                )
        final_inventory = trace[data["months"][-1]]
        final_min = f(policy, "final_min_inventory")
        if final_inventory + tol < final_min:
            errors.append(f"{product}: final inventory {final_inventory:.6f} below minimum {final_min}")

    crew_groups = sorted({key[1] for key in data["crew_capacity"]})
    for month in data["months"]:
        for crew_group in crew_groups:
            used = 0.0
            for product in data["products"]:
                transition = data["campaign_transition"][product]
                used += f(transition, "cold_start_crew_units") * setup_start_value(data, buckets, month, product)
                used += f(transition, "continuation_crew_units") * setup_continuation_value(data, buckets, month, product)
            available = f(data["crew_capacity"][(month, crew_group)], "available_units")
            if used > available + tol:
                errors.append(f"{month}/{crew_group}: setup crew use {used:.6f} exceeds availability {available}")

    for product in data["products"]:
        min_run = int(float(data["campaign_transition"][product]["min_run_months"]))
        for month in data["months"]:
            if setup_start_value(data, buckets, month, product) <= binary_tol:
                continue
            start_pos = data["month_pos"][month]
            run_months = data["months"][start_pos : min(start_pos + min_run, len(data["months"]))]
            active_months = sum(buckets["setup"][(run_month, product)] for run_month in run_months)
            if active_months + binary_tol < len(run_months):
                errors.append(
                    f"{month}/{product}: campaign start is not maintained through "
                    f"{len(run_months)}-month minimum run window"
                )

    for row in data["channel_mix"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        months = data["months"][start : end + 1]
        product = row["product_id"]
        channel = row["channel_id"]
        channel_total = sum(buckets["shipment"][(month, product, channel)] for month in months)
        product_total = sum(total_shipment(data, buckets, month, product) for month in months)
        minimum = f(row, "min_share")
        maximum = f(row, "max_share")
        if channel_total + tol < minimum * product_total:
            errors.append(
                f"{row['mix_id']}: {channel} share {channel_total} below minimum "
                f"{minimum} of product total {product_total}"
            )
        if channel_total > maximum * product_total + tol:
            errors.append(
                f"{row['mix_id']}: {channel} share {channel_total} above maximum "
                f"{maximum} of product total {product_total}"
            )

    components = compute_components(data, buckets)
    return {
        "feasible": not errors,
        "errors": errors,
        "error_count": len(errors),
        "profit": components["profit"],
        "objective": components["profit"],
        "objective_sense": "maximize",
        **components,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate an IndustryOR_27_medium solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

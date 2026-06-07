#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_12"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = [
    "variable",
    "month",
    "plant",
    "product",
    "channel",
    "demand_product",
    "supply_product",
    "quantity",
]
VARIABLES = {
    "regular_production",
    "overtime_production",
    "setup",
    "fulfillment",
    "inventory",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)

    months_rows = sorted(read_csv(data_dir / "months.csv"), key=lambda r: int(r["period_index"]))
    months = [row["month"] for row in months_rows]

    return {
        "config": config,
        "months": months,
        "month_pos": {month: i for i, month in enumerate(months)},
        "products": {row["product_id"]: row for row in read_csv(data_dir / "products.csv")},
        "plants": {row["plant_id"]: row for row in read_csv(data_dir / "plants.csv")},
        "channels": {row["channel_id"]: row for row in read_csv(data_dir / "channels.csv")},
        "plant_products": {
            (row["plant_id"], row["product_id"]): row
            for row in read_csv(data_dir / "plant_product_parameters.csv")
        },
        "product_setup": {
            row["product_id"]: row for row in read_csv(data_dir / "product_setup_rules.csv")
        },
        "availability": {
            (row["month"], row["plant_id"]): row
            for row in read_csv(data_dir / "plant_month_availability.csv")
        },
        "resin_capacity": {
            (row["month"], row["plant_id"], row["resin_family"]): row
            for row in read_csv(data_dir / "resin_capacity.csv")
        },
        "demand": {
            (row["month"], row["channel_id"], row["product_id"]): float(row["demand_units"])
            for row in read_csv(data_dir / "demand.csv")
        },
        "initial_inventory": {
            row["product_id"]: float(row["initial_inventory_units"])
            for row in read_csv(data_dir / "initial_inventory.csv")
        },
        "warehouse_capacity": {
            row["month"]: float(row["space_capacity_units"])
            for row in read_csv(data_dir / "warehouse_capacity.csv")
        },
        "substitutions": {
            (row["demand_product_id"], row["supply_product_id"]): row
            for row in read_csv(data_dir / "substitution_rules.csv")
        },
        "service_rules": {
            (row["channel_id"], row["product_id"]): row
            for row in read_csv(data_dir / "service_rules.csv")
        },
        "contracts": read_csv(data_dir / "contract_commitments.csv"),
        "mold_family_capacity": read_csv(data_dir / "mold_family_capacity.csv"),
        "resin_purge_rules": read_csv(data_dir / "resin_purge_rules.csv"),
        "hygiene_campaign_windows": read_csv(data_dir / "hygiene_campaign_windows.csv"),
    }


def f(row: dict[str, str], name: str) -> float:
    return float(row[name])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def is_binary(value: float, tol: float) -> bool:
    return close(value, 0.0, tol) or close(value, 1.0, tol)


def blank_fields(row: dict[str, str], allowed: set[str]) -> list[str]:
    dims = {"plant", "product", "channel", "demand_product", "supply_product"}
    return sorted(dim for dim in dims - allowed if row[dim].strip())


def adjusted_labor_hours(data: dict, plant: str, product: str, quantity: float) -> float:
    product_row = data["products"][product]
    pp_row = data["plant_products"][(plant, product)]
    return f(product_row, "labor_hours_per_unit") / f(pp_row, "labor_efficiency_multiplier") * quantity


def parse_solution(path: Path, data: dict) -> dict:
    buckets: dict[str, DefaultDict[tuple, float]] = {
        variable: defaultdict(float) for variable in VARIABLES
    }
    errors: list[str] = []

    months = set(data["months"])
    products = set(data["products"])
    plants = set(data["plants"])
    channels = set(data["channels"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            errors.append(f"Solution columns must be exactly {SOLUTION_COLUMNS}")
            return {"buckets": buckets, "errors": errors}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            month = row["month"].strip()
            plant = row["plant"].strip()
            product = row["product"].strip()
            channel = row["channel"].strip()
            demand_product = row["demand_product"].strip()
            supply_product = row["supply_product"].strip()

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

            if variable in {"regular_production", "overtime_production"}:
                bad = blank_fields(row, {"plant", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for {variable}: {bad}")
                    continue
                if plant not in plants or product not in products:
                    errors.append(f"Line {line_no}: unknown plant/product {plant}/{product}")
                    continue
                if abs(quantity) > 1e-9:
                    buckets[variable][(month, plant, product)] += quantity
            elif variable == "setup":
                bad = blank_fields(row, {"product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for setup: {bad}")
                    continue
                if product not in products:
                    errors.append(f"Line {line_no}: unknown product {product}")
                    continue
                if abs(quantity) > 1e-9:
                    buckets[variable][(month, product)] += quantity
            elif variable == "fulfillment":
                bad = blank_fields(row, {"channel", "demand_product", "supply_product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for fulfillment: {bad}")
                    continue
                if channel not in channels or demand_product not in products or supply_product not in products:
                    errors.append(
                        f"Line {line_no}: unknown channel/demand/supply "
                        f"{channel}/{demand_product}/{supply_product}"
                    )
                    continue
                if abs(quantity) > 1e-9:
                    buckets[variable][(month, channel, demand_product, supply_product)] += quantity
            elif variable == "inventory":
                bad = blank_fields(row, {"product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for inventory: {bad}")
                    continue
                if product not in products:
                    errors.append(f"Line {line_no}: unknown product {product}")
                    continue
                if abs(quantity) > 1e-9:
                    buckets[variable][(month, product)] += quantity

    return {"buckets": buckets, "errors": errors}


def compute_objective_components(data: dict, buckets: dict) -> dict[str, float]:
    config = data["config"]
    months = data["months"]
    products = data["products"]
    plant_products = data["plant_products"]
    product_setup = data["product_setup"]
    channels = data["channels"]
    substitutions = data["substitutions"]

    production = sum(
        f(products[product], "base_variable_cost")
        * f(plant_products[(plant, product)], "variable_cost_multiplier")
        * (
            buckets["regular_production"][(month, plant, product)]
            + buckets["overtime_production"][(month, plant, product)]
        )
        for month in months
        for plant, product in plant_products
    )
    overtime_premium = sum(
        float(config["overtime_premium_per_labor_hour"])
        * adjusted_labor_hours(data, plant, product, buckets["overtime_production"][(month, plant, product)])
        for month in months
        for plant, product in plant_products
    )
    setup = sum(
        f(product_setup[product], "fixed_activation_cost")
        * buckets["setup"][(month, product)]
        for month in months
        for product in products
    )
    holding = sum(
        f(products[product], "holding_cost_per_unit_month")
        * buckets["inventory"][(month, product)]
        for month in months
        for product in products
    )
    substitution = sum(
        f(substitutions[(demand_product, supply_product)], "unit_substitution_cost")
        * buckets["fulfillment"][(month, channel, demand_product, supply_product)]
        for month in months
        for channel in channels
        for demand_product, supply_product in substitutions
        if int(float(substitutions[(demand_product, supply_product)]["allowed"])) == 1
    )

    components = {
        "production_cost": production,
        "overtime_premium": overtime_premium,
        "setup_cost": setup,
        "inventory_holding_cost": holding,
        "substitution_cost": substitution,
    }
    return {**components, "total_cost": sum(components.values())}


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    parsed = parse_solution(solution_path, data)
    buckets = parsed["buckets"]
    errors = parsed["errors"]

    config = data["config"]
    tol = float(config["feasibility_tolerance"])
    binary_tol = float(config["binary_tolerance"])

    months = data["months"]
    products = data["products"]
    plants = data["plants"]
    channels = data["channels"]
    plant_products = data["plant_products"]
    product_setup = data["product_setup"]
    availability = data["availability"]
    resin_capacity = data["resin_capacity"]
    demand = data["demand"]
    initial_inventory = data["initial_inventory"]
    warehouse_capacity = data["warehouse_capacity"]
    substitutions = data["substitutions"]
    service_rules = data["service_rules"]

    for variable in ("regular_production", "overtime_production"):
        for month, plant, product in buckets[variable]:
            if (plant, product) not in plant_products and buckets[variable][(month, plant, product)] > tol:
                errors.append(f"{variable}[{month},{plant},{product}] is not a listed plant-product capability")

    for month, product in buckets["setup"]:
        if product not in products and buckets["setup"][(month, product)] > tol:
            errors.append(f"setup[{month},{product}] is not a listed product")

    for month in months:
        for plant, plant_row in plants.items():
            regular_hours = 0.0
            overtime_hours = 0.0
            resin_used: dict[str, float] = defaultdict(float)

            for p2, product in plant_products:
                if p2 != plant:
                    continue
                setup = buckets["setup"][(month, product)]
                regular = buckets["regular_production"][(month, plant, product)]
                overtime = buckets["overtime_production"][(month, plant, product)]
                total = regular + overtime
                pp_row = plant_products[(plant, product)]

                if data["month_pos"][month] < data["month_pos"][pp_row["qualified_from_month"]]:
                    if total > tol:
                        errors.append(f"{plant},{product} is not qualified in {month}")
                if total > f(pp_row, "max_monthly_units") * setup + tol:
                    errors.append(f"production[{month},{plant},{product}] exceeds setup-linked campaign cap")

                regular_hours += adjusted_labor_hours(data, plant, product, regular)
                overtime_hours += adjusted_labor_hours(data, plant, product, overtime)
                product_row = products[product]
                resin_used[product_row["resin_family"]] += f(product_row, "resin_kg_per_unit") * total

            av_row = availability[(month, plant)]
            if regular_hours > f(av_row, "regular_labor_hours") + tol:
                errors.append(f"regular labor capacity exceeded for {month},{plant}")
            if overtime_hours > f(av_row, "overtime_labor_hours") + tol:
                errors.append(f"overtime labor capacity exceeded for {month},{plant}")

            for resin, used in resin_used.items():
                cap_row = resin_capacity[(month, plant, resin)]
                if used > f(cap_row, "resin_kg_capacity") + tol:
                    errors.append(f"resin capacity exceeded for {month},{plant},{resin}")

        for product in products:
            setup = buckets["setup"][(month, product)]
            total = sum(
                buckets["regular_production"][(month, plant, product)]
                + buckets["overtime_production"][(month, plant, product)]
                for plant in plants
                if (plant, product) in plant_products
            )
            if not is_binary(setup, binary_tol):
                errors.append(f"setup[{month},{product}] must be binary")
            if total + tol < f(product_setup[product], "min_total_units_if_activated") * setup:
                errors.append(f"production[{month},{product}] below product setup minimum batch")

    for row in data["mold_family_capacity"]:
        month = row["month"]
        plant = row["plant_id"]
        family_products = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        active = sum(buckets["setup"][(month, product)] for product in family_products)
        total_units = sum(buckets["regular_production"][(month, plant, product)] + buckets["overtime_production"][(month, plant, product)] for product in family_products if (plant, product) in plant_products)
        if active > f(row, "max_active_products") + tol:
            errors.append(f"mold family active-product cap exceeded for {month},{plant},{row['mold_family']}")
        if total_units > f(row, "max_total_units") + tol:
            errors.append(f"mold family total units exceeded for {month},{plant},{row['mold_family']}")

    for row in data["resin_purge_rules"]:
        month = row["month"]
        plant = row["plant_id"]
        resin_families = [item.strip() for item in row["resin_families"].split("|") if item.strip()]
        active_resins = 0
        for resin in resin_families:
            total = sum(buckets["regular_production"][(month, plant, product)] + buckets["overtime_production"][(month, plant, product)] for product, product_row in products.items() if product_row["resin_family"] == resin and (plant, product) in plant_products)
            if total > tol:
                active_resins += 1
        if active_resins > f(row, "max_active_resin_families") + tol:
            errors.append(f"resin purge active-family cap exceeded for {month},{plant}")

    for row in data["hygiene_campaign_windows"]:
        month = row["month"]
        plant = row["plant_id"]
        channel = row["channel_id"]
        listed_products = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        for product in listed_products:
            plant_supply = buckets["regular_production"][(month, plant, product)] + buckets["overtime_production"][(month, plant, product)]
            direct_demand = demand[(month, channel, product)]
            required = f(row, "min_direct_fraction_from_plant") * direct_demand
            if plant_supply + tol < required:
                errors.append(f"hygiene campaign plant supply failed for {month},{plant},{channel},{product}")

    for month, channel, demand_product, supply_product in buckets["fulfillment"]:
        value = buckets["fulfillment"][(month, channel, demand_product, supply_product)]
        rule = substitutions.get((demand_product, supply_product))
        if rule is None or int(float(rule["allowed"])) != 1:
            if value > tol:
                errors.append(
                    f"fulfillment[{month},{channel},{demand_product},{supply_product}] is not an allowed substitution"
                )

    for month in months:
        for channel in channels:
            for product in products:
                dem = demand[(month, channel, product)]
                total = sum(
                    buckets["fulfillment"][(month, channel, product, supply)]
                    for supply in products
                    if int(float(substitutions[(product, supply)]["allowed"])) == 1
                )
                direct = buckets["fulfillment"][(month, channel, product, product)]
                substitute = total - direct
                rule = service_rules[(channel, product)]

                if not close(total, dem, tol):
                    errors.append(
                        f"demand satisfaction failed for {month},{channel},{product}: {total} != {dem}"
                    )
                if direct + tol < f(rule, "min_direct_fraction") * dem:
                    errors.append(f"direct-fill minimum failed for {month},{channel},{product}")
                if substitute > f(rule, "max_substitution_fraction") * dem + tol:
                    errors.append(f"substitution-share cap exceeded for {month},{channel},{product}")

    for month in months:
        used_space = 0.0
        for product, product_row in products.items():
            previous_inventory = (
                initial_inventory[product]
                if month == months[0]
                else buckets["inventory"][(months[months.index(month) - 1], product)]
            )
            made = sum(
                buckets["regular_production"][(month, plant, product)]
                + buckets["overtime_production"][(month, plant, product)]
                for plant in plants
                if (plant, product) in plant_products
            )
            used = sum(
                buckets["fulfillment"][(month, channel, demand_product, product)]
                for channel in channels
                for demand_product in products
                if int(float(substitutions[(demand_product, product)]["allowed"])) == 1
            )
            inventory = buckets["inventory"][(month, product)]
            expected = previous_inventory + made - used
            if not close(inventory, expected, tol):
                errors.append(
                    f"inventory balance failed for {month},{product}: {inventory} != {expected}"
                )
            used_space += f(product_row, "warehouse_space_units") * inventory

            if month == months[-1] and inventory + tol < f(product_row, "terminal_min_inventory_units"):
                errors.append(f"terminal inventory below target for {product}")

        if used_space > warehouse_capacity[month] + tol:
            errors.append(f"warehouse capacity exceeded for {month}")

    for row in data["contracts"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        contract_months = months[start : end + 1]
        channel = row["channel_id"]
        product = row["product_id"]
        actual = sum(
            buckets["fulfillment"][(month, channel, product, product)]
            for month in contract_months
        )
        if actual + tol < f(row, "min_exact_fulfillment_units"):
            errors.append(f"contract commitment failed for {row['contract_id']}")

    components = compute_objective_components(data, buckets)
    total_demand = sum(demand.values())
    total_substitution = sum(
        buckets["fulfillment"][(month, channel, demand_product, supply_product)]
        for month in months
        for channel in channels
        for demand_product in products
        for supply_product in products
        if demand_product != supply_product
        and int(float(substitutions[(demand_product, supply_product)]["allowed"])) == 1
    )
    total_production = sum(
        buckets["regular_production"][(month, plant, product)]
        + buckets["overtime_production"][(month, plant, product)]
        for month in months
        for plant, product in plant_products
    )

    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "objective": components["total_cost"],
        "objective_components": components,
        "diagnostics": {
            "total_demand_units": total_demand,
            "total_production_units": total_production,
            "total_substitution_units": total_substitution,
            "ending_inventory_units": {
                product: buckets["inventory"][(months[-1], product)] for product in products
            },
        },
        "errors": errors[:200],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    result = evaluate(args.solution, args.env_dir)
    if args.summary_only:
        summary = {
            "feasible": result["feasible"],
            "objective": result["objective"],
            "error_count": result["error_count"],
            "errors": result["errors"][:20],
            "diagnostics": result["diagnostics"],
        }
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))

    raise SystemExit(0 if result["feasible"] else 1)


if __name__ == "__main__":
    main()

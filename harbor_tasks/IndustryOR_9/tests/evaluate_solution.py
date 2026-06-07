#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_9"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["variable", "month", "product", "plant", "supplier", "channel", "family", "quantity"]
VARIABLES = {
    "family_active",
    "product_launch",
    "plant_setup",
    "supplier_use",
    "production",
    "outsourcing",
    "sales",
    "backorder",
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
    products = {row["product_id"]: row for row in read_csv(data_dir / "products.csv")}
    families = {row["family_id"]: row for row in read_csv(data_dir / "families.csv")}
    plants = {row["plant_id"]: row for row in read_csv(data_dir / "plants.csv")}
    suppliers = {row["supplier_id"]: row for row in read_csv(data_dir / "outsourcing_suppliers.csv")}
    channels = {row["channel_id"]: row for row in read_csv(data_dir / "channels.csv")}
    materials = {row["material_id"]: row for row in read_csv(data_dir / "materials.csv")}

    return {
        "config": config,
        "months": months,
        "month_pos": {month: i for i, month in enumerate(months)},
        "families": families,
        "products": products,
        "product_family": {product: row["family_id"] for product, row in products.items()},
        "plants": plants,
        "suppliers": suppliers,
        "channels": channels,
        "materials": materials,
        "product_materials": {
            (row["product_id"], row["material_id"]): row
            for row in read_csv(data_dir / "product_materials.csv")
        },
        "material_availability": {
            (row["month"], row["material_id"]): row
            for row in read_csv(data_dir / "material_availability.csv")
        },
        "availability": {
            (row["month"], row["plant_id"]): row
            for row in read_csv(data_dir / "plant_month_availability.csv")
        },
        "plant_products": {
            (row["plant_id"], row["product_id"]): row
            for row in read_csv(data_dir / "plant_product_parameters.csv")
        },
        "supplier_capacity": {
            (row["month"], row["supplier_id"]): row
            for row in read_csv(data_dir / "supplier_month_capacity.csv")
        },
        "supplier_terms": {
            (row["supplier_id"], row["product_id"]): row
            for row in read_csv(data_dir / "supplier_product_terms.csv")
        },
        "demand": {
            (row["month"], row["channel_id"], row["product_id"]): float(row["demand_units"])
            for row in read_csv(data_dir / "demand.csv")
        },
        "service_rules": {
            (row["channel_id"], row["product_id"]): row
            for row in read_csv(data_dir / "service_rules.csv")
        },
        "fulfillment_windows": read_csv(data_dir / "fulfillment_windows.csv"),
        "initial_inventory": {
            row["product_id"]: float(row["initial_inventory_units"])
            for row in read_csv(data_dir / "initial_inventory.csv")
        },
        "warehouse_capacity": {
            row["month"]: float(row["space_capacity_units"])
            for row in read_csv(data_dir / "warehouse_capacity.csv")
        },
        "family_policy": read_csv(data_dir / "family_policy.csv"),
        "product_resilience_rules": read_csv(data_dir / "product_resilience_rules.csv"),
    }


def f(row: dict[str, str], name: str) -> float:
    return float(row[name])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def is_binary(value: float, tol: float) -> bool:
    return close(value, 0.0, tol) or close(value, 1.0, tol)


def blank_fields(row: dict[str, str], allowed: set[str]) -> list[str]:
    dims = {"month", "product", "plant", "supplier", "channel", "family"}
    return sorted(dim for dim in dims - allowed if row[dim].strip())


def product_ids_by_family(data: dict, family: str) -> list[str]:
    return [
        product
        for product, row in data["products"].items()
        if row["family_id"] == family
    ]


def parse_solution(path: Path, data: dict) -> dict:
    buckets: dict[str, DefaultDict[tuple, float]] = {
        variable: defaultdict(float) for variable in VARIABLES
    }
    errors: list[str] = []
    seen: set[tuple[str, tuple]] = set()

    months = set(data["months"])
    products = set(data["products"])
    plants = set(data["plants"])
    suppliers = set(data["suppliers"])
    channels = set(data["channels"])
    families = set(data["families"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            errors.append(f"Solution columns must be exactly {SOLUTION_COLUMNS}")
            return {"buckets": buckets, "errors": errors}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            month = row["month"].strip()
            product = row["product"].strip()
            plant = row["plant"].strip()
            supplier = row["supplier"].strip()
            channel = row["channel"].strip()
            family = row["family"].strip()

            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity is not numeric")
                continue

            if variable not in VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue

            key: tuple
            if variable == "family_active":
                bad = blank_fields(row, {"family"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for family_active: {bad}")
                    continue
                if family not in families:
                    errors.append(f"Line {line_no}: unknown family {family}")
                    continue
                key = (family,)
            elif variable == "product_launch":
                bad = blank_fields(row, {"product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for product_launch: {bad}")
                    continue
                if product not in products:
                    errors.append(f"Line {line_no}: unknown product {product}")
                    continue
                key = (product,)
            elif variable in {"plant_setup", "production"}:
                bad = blank_fields(row, {"month", "plant", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for {variable}: {bad}")
                    continue
                if month not in months or plant not in plants or product not in products:
                    errors.append(f"Line {line_no}: unknown month/plant/product {month}/{plant}/{product}")
                    continue
                key = (month, plant, product)
            elif variable == "supplier_use":
                bad = blank_fields(row, {"month", "supplier"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for supplier_use: {bad}")
                    continue
                if month not in months or supplier not in suppliers:
                    errors.append(f"Line {line_no}: unknown month/supplier {month}/{supplier}")
                    continue
                key = (month, supplier)
            elif variable == "outsourcing":
                bad = blank_fields(row, {"month", "supplier", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for outsourcing: {bad}")
                    continue
                if month not in months or supplier not in suppliers or product not in products:
                    errors.append(f"Line {line_no}: unknown month/supplier/product {month}/{supplier}/{product}")
                    continue
                key = (month, supplier, product)
            elif variable in {"sales", "backorder"}:
                bad = blank_fields(row, {"month", "channel", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for {variable}: {bad}")
                    continue
                if month not in months or channel not in channels or product not in products:
                    errors.append(f"Line {line_no}: unknown month/channel/product {month}/{channel}/{product}")
                    continue
                key = (month, channel, product)
            else:
                bad = blank_fields(row, {"month", "product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for inventory: {bad}")
                    continue
                if month not in months or product not in products:
                    errors.append(f"Line {line_no}: unknown month/product {month}/{product}")
                    continue
                key = (month, product)

            seen_key = (variable, key)
            if seen_key in seen:
                errors.append(f"Line {line_no}: duplicate row for {variable}{key}")
                continue
            seen.add(seen_key)
            buckets[variable][key] += quantity

    return {"buckets": buckets, "errors": errors}


def plant_labor_hours(data: dict, plant: str, product: str, quantity: float) -> float:
    product_row = data["products"][product]
    pp_row = data["plant_products"][(plant, product)]
    return f(product_row, "direct_labor_hours") / f(pp_row, "productivity_multiplier") * quantity


def family_supply(data: dict, buckets: dict, family: str) -> float:
    products = product_ids_by_family(data, family)
    return sum(
        buckets["production"][(month, plant, product)]
        for month in data["months"]
        for plant in data["plants"]
        for product in products
        if (plant, product) in data["plant_products"]
    ) + sum(
        buckets["outsourcing"][(month, supplier, product)]
        for month in data["months"]
        for supplier in data["suppliers"]
        for product in products
        if (supplier, product) in data["supplier_terms"]
    )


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
    families = data["families"]
    plants = data["plants"]
    suppliers = data["suppliers"]
    channels = data["channels"]
    materials = data["materials"]
    plant_products = data["plant_products"]
    supplier_terms = data["supplier_terms"]

    launch = {product: buckets["product_launch"][(product,)] for product in products}
    family_active = {family: buckets["family_active"][(family,)] for family in families}

    for product, value in launch.items():
        if not is_binary(value, binary_tol):
            errors.append(f"product_launch[{product}] must be binary")
    for family, value in family_active.items():
        if not is_binary(value, binary_tol):
            errors.append(f"family_active[{family}] must be binary")

    if sum(round(value) for value in launch.values()) + tol < float(config["min_launched_products"]):
        errors.append("fewer products launched than min_launched_products")
    if sum(round(value) for value in family_active.values()) + tol < float(config["min_active_families"]):
        errors.append("fewer families active than min_active_families")

    for product, product_row in products.items():
        family = product_row["family_id"]
        if launch[product] > family_active[family] + tol:
            errors.append(f"product_launch[{product}] exceeds family_active[{family}]")
    for family in families:
        product_launch_sum = sum(launch[product] for product in product_ids_by_family(data, family))
        if family_active[family] > product_launch_sum + tol:
            errors.append(f"family_active[{family}] has no launched product")

    for row in data["family_policy"]:
        lhs = row["lhs_family"]
        rhs = row["rhs_family"]
        if row["policy_type"] == "mutual_exclusion":
            if family_active[lhs] + family_active[rhs] > 1.0 + tol:
                errors.append(f"family policy {row['policy_id']} failed: {lhs} and {rhs} both active")
        elif row["policy_type"] == "implication":
            if family_active[lhs] > family_active[rhs] + tol:
                errors.append(f"family policy {row['policy_id']} failed: {lhs} requires {rhs}")
        elif row["policy_type"] == "horizon_quantity_cap":
            lhs_supply = family_supply(data, buckets, lhs)
            rhs_supply = family_supply(data, buckets, rhs)
            ratio = float(row["ratio"])
            if lhs_supply > ratio * rhs_supply + tol:
                errors.append(
                    f"family policy {row['policy_id']} failed: {lhs} supply {lhs_supply} > {ratio} * {rhs} supply {rhs_supply}"
                )
        else:
            errors.append(f"unknown family policy type {row['policy_type']}")

    valid_plant_products = set(plant_products)
    for month, plant, product in list(buckets["production"].keys()) + list(buckets["plant_setup"].keys()):
        if (plant, product) not in valid_plant_products:
            value = buckets["production"][(month, plant, product)] + buckets["plant_setup"][(month, plant, product)]
            if value > tol:
                errors.append(f"{plant},{product} is not a listed plant-product capability")

    for month in months:
        for plant, plant_row in plants.items():
            setup_count = 0.0
            labor_used = 0.0
            for product in products:
                if (plant, product) not in plant_products:
                    continue
                setup = buckets["plant_setup"][(month, plant, product)]
                production = buckets["production"][(month, plant, product)]
                pp_row = plant_products[(plant, product)]
                av = f(data["availability"][(month, plant)], "labor_capacity_factor")

                if not is_binary(setup, binary_tol):
                    errors.append(f"plant_setup[{month},{plant},{product}] must be binary")
                if setup > launch[product] + tol:
                    errors.append(f"plant_setup[{month},{plant},{product}] exceeds product_launch[{product}]")
                if data["month_pos"][month] < data["month_pos"][pp_row["qualified_from_month"]]:
                    if production > tol or setup > tol:
                        errors.append(f"{plant},{product} is not qualified in {month}")
                if production > f(pp_row, "max_monthly_units") * av * setup + tol:
                    errors.append(f"production[{month},{plant},{product}] exceeds setup-linked cap")
                if production + tol < f(pp_row, "min_batch_units_if_produced") * setup:
                    errors.append(f"production[{month},{plant},{product}] below setup minimum batch")
                setup_count += setup
                labor_used += plant_labor_hours(data, plant, product, production)

            if setup_count > f(plant_row, "max_setup_campaigns") + tol:
                errors.append(f"setup campaign cap exceeded for {month},{plant}")
            labor_cap = f(plant_row, "monthly_labor_hours") * f(data["availability"][(month, plant)], "labor_capacity_factor")
            if labor_used > labor_cap + tol:
                errors.append(f"labor capacity exceeded for {month},{plant}")

    for month in months:
        for material in materials:
            usage = 0.0
            for plant, product in plant_products:
                mat_row = data["product_materials"].get((product, material))
                if mat_row is not None:
                    usage += f(mat_row, "units_per_inhouse_unit") * buckets["production"][(month, plant, product)]
            availability = data["material_availability"][(month, material)]
            if usage > f(availability, "available_units") + tol:
                errors.append(f"material availability exceeded for {month},{material}")

    valid_supplier_terms = set(supplier_terms)
    for month, supplier, product in buckets["outsourcing"]:
        if (supplier, product) not in valid_supplier_terms and buckets["outsourcing"][(month, supplier, product)] > tol:
            errors.append(f"outsourcing[{month},{supplier},{product}] has no supplier-product term")

    for month in months:
        for supplier in suppliers:
            use = buckets["supplier_use"][(month, supplier)]
            if not is_binary(use, binary_tol):
                errors.append(f"supplier_use[{month},{supplier}] must be binary")
            total_out = sum(
                buckets["outsourcing"][(month, supplier, product)]
                for product in products
                if (supplier, product) in supplier_terms
            )
            cap_row = data["supplier_capacity"][(month, supplier)]
            if total_out > f(cap_row, "total_monthly_capacity") * use + tol:
                errors.append(f"outsourcing total exceeds supplier capacity for {month},{supplier}")
            if total_out + tol < f(cap_row, "min_monthly_units_if_used") * use:
                errors.append(f"outsourcing total below supplier minimum for {month},{supplier}")

            for product in products:
                value = buckets["outsourcing"][(month, supplier, product)]
                term = supplier_terms.get((supplier, product))
                if term is None:
                    if value > tol:
                        errors.append(f"outsourcing[{month},{supplier},{product}] has no allowed term")
                    continue
                allowed = int(float(term["allowed"]))
                qualified = data["month_pos"][month] >= data["month_pos"][term["qualified_from_month"]]
                if (not allowed or not qualified) and value > tol:
                    errors.append(f"outsourcing[{month},{supplier},{product}] is not allowed or qualified")
                if value > f(term, "monthly_product_capacity") * use + tol:
                    errors.append(f"outsourcing[{month},{supplier},{product}] exceeds product cap")
                if value > f(term, "monthly_product_capacity") * launch[product] + tol:
                    errors.append(f"outsourcing[{month},{supplier},{product}] exceeds product_launch[{product}]")

    for product, product_row in products.items():
        total_outsourced = sum(
            buckets["outsourcing"][(month, supplier, product)]
            for month in months
            for supplier in suppliers
            if (supplier, product) in supplier_terms
        )
        total_sales = sum(
            buckets["sales"][(month, channel, product)]
            for month in months
            for channel in channels
        )
        if total_outsourced > f(product_row, "max_horizon_outsource_share") * total_sales + tol:
            errors.append(f"outsourcing share cap exceeded for {product}")

    for rule in data["product_resilience_rules"]:
        product = rule["product_id"]
        distinct_plants = sum(
            1
            for plant in plants
            if sum(buckets["production"][(month, plant, product)] for month in months) > tol
        )
        if distinct_plants + tol < f(rule, "min_distinct_plants") * launch[product]:
            errors.append(f"{product}: produced in {distinct_plants} plants, below resilience minimum {rule['min_distinct_plants']}")

    for month in months:
        used_space = 0.0
        for product, product_row in products.items():
            previous_inv = (
                data["initial_inventory"][product] * launch[product]
                if month == months[0]
                else buckets["inventory"][(months[months.index(month) - 1], product)]
            )
            made = sum(
                buckets["production"][(month, plant, product)]
                for plant in plants
                if (plant, product) in plant_products
            )
            outsourced = sum(
                buckets["outsourcing"][(month, supplier, product)]
                for supplier in suppliers
                if (supplier, product) in supplier_terms
            )
            sold = sum(buckets["sales"][(month, channel, product)] for channel in channels)
            inventory = buckets["inventory"][(month, product)]
            expected = previous_inv + made + outsourced - sold
            if not close(inventory, expected, tol):
                errors.append(f"inventory balance failed for {month},{product}: {inventory} != {expected}")
            if month == months[-1] and inventory + tol < f(product_row, "terminal_min_inventory") * launch[product]:
                errors.append(f"terminal inventory below target for {product}")
            used_space += f(product_row, "warehouse_space_units") * inventory

        if used_space > data["warehouse_capacity"][month] + tol:
            errors.append(f"warehouse capacity exceeded for {month}")

    for channel in channels:
        for product in products:
            total_sales = 0.0
            total_launched_demand = 0.0
            for month in months:
                previous_backorder = (
                    0.0
                    if month == months[0]
                    else buckets["backorder"][(months[months.index(month) - 1], channel, product)]
                )
                dem = data["demand"][(month, channel, product)] * launch[product]
                sales = buckets["sales"][(month, channel, product)]
                backorder = buckets["backorder"][(month, channel, product)]
                expected = previous_backorder + dem - sales
                if not close(backorder, expected, tol):
                    errors.append(f"backorder balance failed for {month},{channel},{product}: {backorder} != {expected}")
                rule = data["service_rules"][(channel, product)]
                if backorder > f(rule, "max_monthly_backorder_fraction") * dem + tol:
                    errors.append(f"monthly backorder cap exceeded for {month},{channel},{product}")
                total_sales += sales
                total_launched_demand += dem
                if month == months[-1] and backorder > tol:
                    errors.append(f"terminal backorder must be zero for {channel},{product}")

            if total_sales + tol < f(data["service_rules"][(channel, product)], "min_horizon_fill_rate") * total_launched_demand:
                errors.append(f"horizon fill-rate commitment failed for {channel},{product}")

    for row in data["fulfillment_windows"]:
        month = row["month"]
        channel = row["channel_id"]
        product = row["product_id"]
        required = f(row, "min_sales_fraction_of_current_demand") * data["demand"][(month, channel, product)] * launch[product]
        actual = buckets["sales"][(month, channel, product)]
        if actual + tol < required:
            errors.append(f"fulfillment window failed for {month},{channel},{product}")

    components = compute_objective_components(data, buckets)
    profit = components["revenue"] - components["total_cost"]

    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "profit": profit,
        "objective_components": components,
        "errors": errors[:200],
        "error_count": len(errors),
    }


def compute_objective_components(data: dict, buckets: dict) -> dict[str, float]:
    months = data["months"]
    products = data["products"]
    channels = data["channels"]
    plants = data["plants"]
    suppliers = data["suppliers"]
    plant_products = data["plant_products"]
    supplier_terms = data["supplier_terms"]
    materials = data["materials"]

    revenue = sum(
        f(products[product], "sales_price")
        * f(channels[channel], "price_multiplier")
        * buckets["sales"][(month, channel, product)]
        for month in months
        for channel in channels
        for product in products
    )
    material_cost = sum(
        f(data["material_availability"][(month, material)], "unit_cost")
        * f(data["product_materials"][(product, material)], "units_per_inhouse_unit")
        * buckets["production"][(month, plant, product)]
        for month in months
        for plant, product in plant_products
        for material in materials
        if (product, material) in data["product_materials"]
    )
    labor_cost = sum(
        f(plants[plant], "labor_cost_per_hour")
        * plant_labor_hours(data, plant, product, buckets["production"][(month, plant, product)])
        for month in months
        for plant, product in plant_products
    )
    plant_overhead = sum(
        f(plants[plant], "fixed_monthly_overhead")
        for month in months
        for plant in plants
    )
    setup = sum(
        f(data["plant_products"][(plant, product)], "setup_cost_per_month")
        * buckets["plant_setup"][(month, plant, product)]
        for month in months
        for plant, product in plant_products
    )
    launch = sum(
        f(products[product], "launch_fixed_cost") * buckets["product_launch"][(product,)]
        for product in products
    )
    outsourcing = sum(
        f(supplier_terms[(supplier, product)], "unit_cost")
        * buckets["outsourcing"][(month, supplier, product)]
        for month in months
        for supplier, product in supplier_terms
    )
    supplier_fixed = sum(
        f(suppliers[supplier], "fixed_monthly_cost_if_used")
        * buckets["supplier_use"][(month, supplier)]
        for month in months
        for supplier in suppliers
    )
    holding = sum(
        f(products[product], "inventory_holding_cost")
        * buckets["inventory"][(month, product)]
        for month in months
        for product in products
    )
    backorder = sum(
        f(products[product], "backorder_cost")
        * f(channels[channel], "backorder_penalty_multiplier")
        * buckets["backorder"][(month, channel, product)]
        for month in months
        for channel in channels
        for product in products
    )

    costs = {
        "material_cost": material_cost,
        "labor_cost": labor_cost,
        "plant_overhead": plant_overhead,
        "setup": setup,
        "launch": launch,
        "outsourcing": outsourcing,
        "supplier_fixed": supplier_fixed,
        "holding": holding,
        "backorder": backorder,
    }
    return {"revenue": revenue, **costs, "total_cost": sum(costs.values())}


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
            "profit": result["profit"],
            "error_count": result["error_count"],
            "errors": result["errors"][:20],
        }
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))

    raise SystemExit(0 if result["feasible"] else 1)


if __name__ == "__main__":
    main()

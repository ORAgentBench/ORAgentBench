#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_6"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = [
    "variable",
    "quarter",
    "product",
    "cell",
    "supplier",
    "customer",
    "material",
    "quantity",
]
VARIABLES = {
    "regular_production",
    "overtime_production",
    "setup",
    "procure_material",
    "supplier_use",
    "subcontract",
    "ship",
    "backlog",
    "inventory",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)

    quarter_rows = sorted(read_csv(data_dir / "quarters.csv"), key=lambda r: int(r["period_index"]))
    quarters = [row["quarter"] for row in quarter_rows]

    return {
        "config": config,
        "quarters": quarters,
        "quarter_pos": {quarter: i for i, quarter in enumerate(quarters)},
        "products": {row["product_id"]: row for row in read_csv(data_dir / "products.csv")},
        "customers": {row["customer_id"]: row for row in read_csv(data_dir / "customers.csv")},
        "cells": {row["cell_id"]: row for row in read_csv(data_dir / "production_cells.csv")},
        "cell_products": {
            (row["cell_id"], row["product_id"]): row
            for row in read_csv(data_dir / "cell_product_parameters.csv")
        },
        "availability": {
            (row["quarter"], row["cell_id"]): row
            for row in read_csv(data_dir / "quarter_cell_availability.csv")
        },
        "overrides": {
            (row["quarter"], row["cell_id"], row["product_id"]): row
            for row in read_csv(data_dir / "product_quarter_overrides.csv")
        },
        "materials": {row["material_id"]: row for row in read_csv(data_dir / "materials.csv")},
        "bom": {
            (row["product_id"], row["material_id"]): float(row["units_material_per_unit_product"])
            for row in read_csv(data_dir / "material_bom.csv")
        },
        "material_supply": {
            (row["quarter"], row["material_id"]): row
            for row in read_csv(data_dir / "material_supply.csv")
        },
        "suppliers": {
            row["supplier_id"]: row for row in read_csv(data_dir / "subcontract_suppliers.csv")
        },
        "supplier_capacity": {
            (row["quarter"], row["supplier_id"]): row
            for row in read_csv(data_dir / "supplier_quarter_capacity.csv")
        },
        "supplier_terms": {
            (row["supplier_id"], row["product_id"]): row
            for row in read_csv(data_dir / "supplier_product_terms.csv")
        },
        "demand": {
            (row["quarter"], row["customer_id"], row["product_id"]): float(row["demand_units"])
            for row in read_csv(data_dir / "demand.csv")
        },
        "initial_inventory": {
            row["product_id"]: float(row["initial_inventory_units"])
            for row in read_csv(data_dir / "initial_inventory.csv")
        },
        "warehouse_capacity": {
            row["quarter"]: float(row["space_capacity_units"])
            for row in read_csv(data_dir / "warehouse_capacity.csv")
        },
        "service_rules": {
            (row["customer_id"], row["product_id"]): row
            for row in read_csv(data_dir / "service_rules.csv")
        },
        "fulfillment_windows": read_csv(data_dir / "fulfillment_windows.csv"),
        "customer_certification_rules": read_csv(data_dir / "customer_certification_rules.csv"),
        "cell_certification_capacity": read_csv(data_dir / "cell_certification_capacity.csv"),
        "supplier_customer_eligibility": read_csv(data_dir / "supplier_customer_eligibility.csv"),
    }


def f(row: dict[str, str], name: str) -> float:
    return float(row[name])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def is_binary(value: float, tol: float) -> bool:
    return close(value, 0.0, tol) or close(value, 1.0, tol)


def blank_fields(row: dict[str, str], allowed: set[str]) -> list[str]:
    dims = {"product", "cell", "supplier", "customer", "material"}
    return [dim for dim in dims - allowed if row[dim].strip()]


def parse_solution(path: Path, data: dict) -> dict:
    buckets: dict[str, DefaultDict[tuple, float]] = {
        variable: defaultdict(float) for variable in VARIABLES
    }
    errors: list[str] = []

    quarters = set(data["quarters"])
    products = set(data["products"])
    cells = set(data["cells"])
    suppliers = set(data["suppliers"])
    customers = set(data["customers"])
    materials = set(data["materials"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            errors.append(f"Solution columns must be exactly {SOLUTION_COLUMNS}")
            return {"buckets": buckets, "errors": errors}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            quarter = row["quarter"].strip()
            product = row["product"].strip()
            cell = row["cell"].strip()
            supplier = row["supplier"].strip()
            customer = row["customer"].strip()
            material = row["material"].strip()

            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity is not numeric")
                continue

            if variable not in VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue
            if quarter not in quarters:
                errors.append(f"Line {line_no}: unknown quarter {quarter}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue
            if abs(quantity) <= 1e-9:
                continue

            if variable in {"regular_production", "overtime_production", "setup"}:
                bad = blank_fields(row, {"product", "cell"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for {variable}: {bad}")
                    continue
                if product not in products or cell not in cells:
                    errors.append(f"Line {line_no}: unknown product/cell {product}/{cell}")
                    continue
                buckets[variable][(quarter, cell, product)] += quantity
            elif variable == "procure_material":
                bad = blank_fields(row, {"material"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for procure_material: {bad}")
                    continue
                if material not in materials:
                    errors.append(f"Line {line_no}: unknown material {material}")
                    continue
                buckets[variable][(quarter, material)] += quantity
            elif variable == "supplier_use":
                bad = blank_fields(row, {"supplier"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for supplier_use: {bad}")
                    continue
                if supplier not in suppliers:
                    errors.append(f"Line {line_no}: unknown supplier {supplier}")
                    continue
                buckets[variable][(quarter, supplier)] += quantity
            elif variable == "subcontract":
                bad = blank_fields(row, {"product", "supplier"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for subcontract: {bad}")
                    continue
                if product not in products or supplier not in suppliers:
                    errors.append(f"Line {line_no}: unknown product/supplier {product}/{supplier}")
                    continue
                buckets[variable][(quarter, supplier, product)] += quantity
            elif variable in {"ship", "backlog"}:
                bad = blank_fields(row, {"product", "customer"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for {variable}: {bad}")
                    continue
                if product not in products or customer not in customers:
                    errors.append(f"Line {line_no}: unknown product/customer {product}/{customer}")
                    continue
                buckets[variable][(quarter, customer, product)] += quantity
            elif variable == "inventory":
                bad = blank_fields(row, {"product"})
                if bad:
                    errors.append(f"Line {line_no}: unexpected fields for inventory: {bad}")
                    continue
                if product not in products:
                    errors.append(f"Line {line_no}: unknown product {product}")
                    continue
                buckets[variable][(quarter, product)] += quantity

    return {"buckets": buckets, "errors": errors}


def production_hours(data: dict, cell: str, product: str, quantity: float) -> float:
    product_row = data["products"][product]
    cp_row = data["cell_products"][(cell, product)]
    return f(product_row, "processing_hours_per_unit") / f(cp_row, "labor_efficiency_multiplier") * quantity


def campaign_cap(data: dict, quarter: str, cell: str, product: str) -> float:
    override = data["overrides"].get((quarter, cell, product))
    if override is not None:
        return f(override, "max_units_override")
    cp_row = data["cell_products"][(cell, product)]
    availability = data["availability"][(quarter, cell)]
    return f(cp_row, "max_units_per_quarter") * f(availability, "regular_capacity_factor")


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    parsed = parse_solution(solution_path, data)
    buckets = parsed["buckets"]
    errors = parsed["errors"]

    tol = float(data["config"]["feasibility_tolerance"])
    binary_tol = float(data["config"]["binary_tolerance"])

    quarters = data["quarters"]
    products = data["products"]
    customers = data["customers"]
    cells = data["cells"]
    cell_products = data["cell_products"]
    availability = data["availability"]
    materials = data["materials"]
    bom = data["bom"]
    material_supply = data["material_supply"]
    suppliers = data["suppliers"]
    supplier_capacity = data["supplier_capacity"]
    supplier_terms = data["supplier_terms"]
    demand = data["demand"]
    initial_inventory = data["initial_inventory"]
    warehouse_capacity = data["warehouse_capacity"]
    service_rules = data["service_rules"]

    valid_cell_products = set(cell_products)
    for variable in ("regular_production", "overtime_production", "setup"):
        for quarter, cell, product in buckets[variable]:
            if (cell, product) not in valid_cell_products and buckets[variable][(quarter, cell, product)] > tol:
                errors.append(f"{variable}[{quarter},{cell},{product}] is not a listed capability")

    valid_supplier_terms = set(supplier_terms)
    for quarter, supplier, product in buckets["subcontract"]:
        if (supplier, product) not in valid_supplier_terms and buckets["subcontract"][(quarter, supplier, product)] > tol:
            errors.append(f"subcontract[{quarter},{supplier},{product}] has no supplier-product term")

    for quarter in quarters:
        for cell, cell_row in cells.items():
            regular_used = 0.0
            overtime_used = 0.0
            for c2, product in cell_products:
                if c2 != cell:
                    continue
                regular_used += production_hours(
                    data, cell, product, buckets["regular_production"][(quarter, cell, product)]
                )
                overtime_used += production_hours(
                    data, cell, product, buckets["overtime_production"][(quarter, cell, product)]
                )
            av = availability[(quarter, cell)]
            regular_cap = f(cell_row, "regular_hours_per_quarter") * f(av, "regular_capacity_factor")
            overtime_cap = f(cell_row, "overtime_hours_per_quarter") * f(av, "overtime_capacity_factor")
            if regular_used > regular_cap + tol:
                errors.append(f"regular hour capacity exceeded for {quarter},{cell}")
            if overtime_used > overtime_cap + tol:
                errors.append(f"overtime hour capacity exceeded for {quarter},{cell}")

        for (cell, product), cp_row in cell_products.items():
            setup = buckets["setup"][(quarter, cell, product)]
            regular = buckets["regular_production"][(quarter, cell, product)]
            overtime = buckets["overtime_production"][(quarter, cell, product)]
            total = regular + overtime
            if not is_binary(setup, binary_tol):
                errors.append(f"setup[{quarter},{cell},{product}] must be binary")
            if data["quarter_pos"][quarter] < data["quarter_pos"][cp_row["qualified_from_quarter"]]:
                if total > tol or setup > tol:
                    errors.append(f"{cell},{product} is not qualified in {quarter}")
            cap = campaign_cap(data, quarter, cell, product)
            if total > cap * setup + tol:
                errors.append(f"production[{quarter},{cell},{product}] exceeds setup-linked cap")
            if total + tol < f(cp_row, "min_batch_units_if_setup") * setup:
                errors.append(f"production[{quarter},{cell},{product}] below setup minimum batch")

        for material in materials:
            procured = buckets["procure_material"][(quarter, material)]
            consumed = sum(
                bom[(product, material)]
                * (
                    buckets["regular_production"][(quarter, cell, product)]
                    + buckets["overtime_production"][(quarter, cell, product)]
                )
                for cell, product in cell_products
            )
            if not close(procured, consumed, tol):
                errors.append(f"material balance failed for {quarter},{material}: {procured} != {consumed}")
            if procured > f(material_supply[(quarter, material)], "max_available_units") + tol:
                errors.append(f"material supply exceeded for {quarter},{material}")

        for supplier in suppliers:
            use = buckets["supplier_use"][(quarter, supplier)]
            if not is_binary(use, binary_tol):
                errors.append(f"supplier_use[{quarter},{supplier}] must be binary")
            total = sum(
                buckets["subcontract"][(quarter, supplier, product)]
                for s2, product in supplier_terms
                if s2 == supplier
            )
            cap_row = supplier_capacity[(quarter, supplier)]
            if total > f(cap_row, "total_capacity_units") * use + tol:
                errors.append(f"subcontract total exceeds supplier capacity for {quarter},{supplier}")
            if total + tol < f(cap_row, "min_units_if_used") * use:
                errors.append(f"subcontract total below supplier minimum for {quarter},{supplier}")

            for s2, product in supplier_terms:
                if s2 != supplier:
                    continue
                value = buckets["subcontract"][(quarter, supplier, product)]
                term = supplier_terms[(supplier, product)]
                allowed = int(float(term["allowed"]))
                qualified = data["quarter_pos"][quarter] >= data["quarter_pos"][term["qualified_from_quarter"]]
                if (not allowed or not qualified) and value > tol:
                    errors.append(f"subcontract[{quarter},{supplier},{product}] is not allowed or qualified")
                if value > f(term, "quarter_product_capacity") * use + tol:
                    errors.append(f"subcontract[{quarter},{supplier},{product}] exceeds product cap")

    for product, product_row in products.items():
        total_subcontract = sum(
            buckets["subcontract"][(quarter, supplier, product)]
            for quarter in quarters
            for supplier in suppliers
        )
        total_ship = sum(
            buckets["ship"][(quarter, customer, product)]
            for quarter in quarters
            for customer in customers
        )
        if total_subcontract > f(product_row, "max_horizon_subcontract_share") * total_ship + tol:
            errors.append(f"subcontract share cap exceeded for {product}")

    for q_idx, quarter in enumerate(quarters):
        used_space = 0.0
        for product, product_row in products.items():
            previous = initial_inventory[product] if q_idx == 0 else buckets["inventory"][(quarters[q_idx - 1], product)]
            made = sum(
                buckets["regular_production"][(quarter, cell, product)]
                + buckets["overtime_production"][(quarter, cell, product)]
                for cell in cells
                if (cell, product) in cell_products
            )
            subcontracted = sum(buckets["subcontract"][(quarter, supplier, product)] for supplier in suppliers)
            shipped = sum(buckets["ship"][(quarter, customer, product)] for customer in customers)
            inventory = buckets["inventory"][(quarter, product)]
            expected = previous + made + subcontracted - shipped
            if not close(inventory, expected, tol):
                errors.append(f"inventory balance failed for {quarter},{product}: {inventory} != {expected}")
            used_space += f(product_row, "warehouse_space_units") * inventory
            if q_idx == len(quarters) - 1 and inventory + tol < f(product_row, "terminal_min_inventory"):
                errors.append(f"terminal inventory below target for {product}")
        if used_space > warehouse_capacity[quarter] + tol:
            errors.append(f"warehouse capacity exceeded for {quarter}")

    for customer in customers:
        for product in products:
            total_ship = 0.0
            total_demand = 0.0
            for q_idx, quarter in enumerate(quarters):
                previous = 0.0 if q_idx == 0 else buckets["backlog"][(quarters[q_idx - 1], customer, product)]
                dem = demand[(quarter, customer, product)]
                shipped = buckets["ship"][(quarter, customer, product)]
                backlog = buckets["backlog"][(quarter, customer, product)]
                expected = previous + dem - shipped
                if not close(backlog, expected, tol):
                    errors.append(f"backlog balance failed for {quarter},{customer},{product}: {backlog} != {expected}")
                if backlog > f(service_rules[(customer, product)], "max_quarterly_backlog_fraction") * dem + tol:
                    errors.append(f"quarterly backlog cap exceeded for {quarter},{customer},{product}")
                if q_idx == len(quarters) - 1 and backlog > tol:
                    errors.append(f"terminal backlog must be zero for {customer},{product}")
                total_ship += shipped
                total_demand += dem
            if total_ship + tol < f(service_rules[(customer, product)], "min_horizon_fill_rate") * total_demand:
                errors.append(f"horizon fill rate failed for {customer},{product}")

    for row in data["cell_certification_capacity"]:
        quarter = row["quarter"]
        cell = row["cell_id"]
        products_in_cert = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        produced = sum(buckets["regular_production"][(quarter, cell, product)] + buckets["overtime_production"][(quarter, cell, product)] for product in products_in_cert if (cell, product) in cell_products)
        if produced > f(row, "max_certified_units") + tol:
            errors.append(f"certification capacity exceeded for {quarter},{cell},{row['certification_id']}")

    for row in data["customer_certification_rules"]:
        customer = row["customer_id"]
        product = row["product_id"]
        allowed_cells = {item.strip() for item in row["allowed_cells"].split("|") if item.strip()}
        allowed_suppliers = {item.strip() for item in row["allowed_suppliers"].split("|") if item.strip()}
        certified_supply = sum(buckets["regular_production"][(q, cell, product)] + buckets["overtime_production"][(q, cell, product)] for q in quarters for cell in allowed_cells if (cell, product) in cell_products)
        certified_supply += sum(buckets["subcontract"][(q, supplier, product)] for q in quarters for supplier in allowed_suppliers if (supplier, product) in supplier_terms)
        shipped = sum(buckets["ship"][(q, customer, product)] for q in quarters)
        if certified_supply + tol < f(row, "min_certified_fraction") * shipped:
            errors.append(f"customer certification rule failed for {customer},{product}")

    for row in data["fulfillment_windows"]:
        quarter = row["quarter"]
        customer = row["customer_id"]
        product = row["product_id"]
        required = f(row, "min_ship_fraction_of_current_demand") * demand[(quarter, customer, product)]
        actual = buckets["ship"][(quarter, customer, product)]
        if actual + tol < required:
            errors.append(f"fulfillment window failed for {quarter},{customer},{product}")

    components = compute_objective_components(data, buckets)
    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "total_cost": components["total_cost"],
        "objective_components": components,
        "errors": errors[:200],
        "error_count": len(errors),
    }


def compute_objective_components(data: dict, buckets: dict) -> dict[str, float]:
    quarters = data["quarters"]
    products = data["products"]
    customers = data["customers"]
    cells = data["cells"]
    cell_products = data["cell_products"]
    materials = data["materials"]
    suppliers = data["suppliers"]
    supplier_terms = data["supplier_terms"]

    conversion = sum(
        f(products[product], "conversion_cost_per_unit")
        * f(cell_products[(cell, product)], "conversion_cost_multiplier")
        * (
            buckets["regular_production"][(quarter, cell, product)]
            + buckets["overtime_production"][(quarter, cell, product)]
        )
        for quarter in quarters
        for cell, product in cell_products
    )
    overtime = sum(
        f(cells[cell], "hourly_overtime_premium")
        * production_hours(data, cell, product, buckets["overtime_production"][(quarter, cell, product)])
        for quarter in quarters
        for cell, product in cell_products
    )
    material = sum(
        f(materials[material_id], "cost_per_unit")
        * buckets["procure_material"][(quarter, material_id)]
        for quarter in quarters
        for material_id in materials
    )
    cell_fixed = sum(
        f(cells[cell], "fixed_operating_cost_per_quarter")
        for quarter in quarters
        for cell in cells
    )
    setup = sum(
        f(cell_products[(cell, product)], "setup_cost_per_quarter")
        * buckets["setup"][(quarter, cell, product)]
        for quarter in quarters
        for cell, product in cell_products
    )
    subcontract = sum(
        f(supplier_terms[(supplier, product)], "unit_cost")
        * buckets["subcontract"][(quarter, supplier, product)]
        for quarter in quarters
        for supplier, product in supplier_terms
    )
    supplier_fixed = sum(
        f(suppliers[supplier], "fixed_cost_per_quarter_if_used")
        * buckets["supplier_use"][(quarter, supplier)]
        for quarter in quarters
        for supplier in suppliers
    )
    holding = sum(
        f(products[product], "holding_cost_per_unit_quarter")
        * buckets["inventory"][(quarter, product)]
        for quarter in quarters
        for product in products
    )
    delay = sum(
        f(products[product], "delay_penalty_per_unit_quarter")
        * f(customers[customer], "delay_penalty_multiplier")
        * buckets["backlog"][(quarter, customer, product)]
        for quarter in quarters
        for customer in customers
        for product in products
    )

    costs = {
        "conversion": conversion,
        "overtime": overtime,
        "material": material,
        "cell_fixed": cell_fixed,
        "setup": setup,
        "subcontract": subcontract,
        "supplier_fixed": supplier_fixed,
        "holding": holding,
        "delay": delay,
    }
    return {**costs, "total_cost": sum(costs.values())}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    result = evaluate(args.solution, args.env_dir)
    if args.summary_only:
        result = {
            "feasible": result["feasible"],
            "total_cost": result["total_cost"],
            "error_count": result["error_count"],
            "errors": result["errors"][:20],
        }
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["feasible"] else 1)


if __name__ == "__main__":
    main()


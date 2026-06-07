#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "IndustryOR_3_easy"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["variable", "product", "channel", "quantity"]
VARIABLES = {"production", "outsourcing", "sales", "inventory"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)
    products = {row["product_id"]: row for row in read_csv(data_dir / "products.csv")}
    channels = {row["channel_id"]: row for row in read_csv(data_dir / "channels.csv")}
    demand = {
        (row["channel_id"], row["product_id"]): float(row["demand_units"])
        for row in read_csv(data_dir / "demand.csv")
    }
    outsourcing = {
        row["product_id"]: row for row in read_csv(data_dir / "outsourcing_terms.csv")
    }
    materials = {row["material_id"]: row for row in read_csv(data_dir / "materials.csv")}
    product_materials = {
        (row["product_id"], row["material_id"]): float(row["units_per_inhouse_unit"])
        for row in read_csv(data_dir / "product_materials.csv")
    }
    channel_commitments = {
        (row["channel_id"], row["product_id"]): float(row["min_sales_units"])
        for row in read_csv(data_dir / "channel_commitments.csv")
    }
    return {
        "config": config,
        "products": products,
        "channels": channels,
        "demand": demand,
        "outsourcing": outsourcing,
        "materials": materials,
        "product_materials": product_materials,
        "channel_commitments": channel_commitments,
    }


def f(row: dict[str, str], name: str) -> float:
    return float(row[name])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def parse_solution(path: Path, data: dict) -> dict:
    buckets = {variable: defaultdict(float) for variable in VARIABLES}
    errors: list[str] = []
    products = set(data["products"])
    channels = set(data["channels"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            errors.append(f"Solution columns must be exactly {SOLUTION_COLUMNS}")
            return {"buckets": buckets, "errors": errors}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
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
            if product not in products:
                errors.append(f"Line {line_no}: unknown product {product}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue
            if abs(quantity) <= 1e-9:
                continue
            if variable == "sales":
                if channel not in channels:
                    errors.append(f"Line {line_no}: unknown channel {channel}")
                    continue
                buckets[variable][(channel, product)] += quantity
            else:
                if channel:
                    errors.append(f"Line {line_no}: channel must be blank for {variable}")
                    continue
                buckets[variable][product] += quantity
    return {"buckets": buckets, "errors": errors}


def compute_objective_components(data: dict, buckets: dict) -> dict[str, float]:
    products = data["products"]
    channels = data["channels"]
    demand = data["demand"]
    outsourcing_terms = data["outsourcing"]
    revenue = sum(
        f(products[product], "sales_price")
        * f(channels[channel], "price_multiplier")
        * buckets["sales"][(channel, product)]
        for channel, product in demand
    )
    production_cost = sum(
        (
            f(products[product], "raw_material_cost")
            + f(products[product], "labor_hours_per_unit") * float(data["config"]["regular_labor_cost_per_hour"])
        )
        * buckets["production"][product]
        for product in products
    )
    outsourcing_cost = sum(
        f(outsourcing_terms[product], "unit_cost") * buckets["outsourcing"][product]
        for product in products
    )
    holding = sum(
        f(products[product], "inventory_holding_cost") * buckets["inventory"][product]
        for product in products
    )
    costs = {
        "production_cost": production_cost,
        "outsourcing_cost": outsourcing_cost,
        "holding": holding,
    }
    return {"revenue": revenue, **costs, "total_cost": sum(costs.values())}


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    parsed = parse_solution(solution_path, data)
    buckets = parsed["buckets"]
    errors = parsed["errors"]
    config = data["config"]
    tol = float(config["feasibility_tolerance"])

    products = data["products"]
    demand = data["demand"]
    outsourcing_terms = data["outsourcing"]

    used_labor = 0.0
    used_space = 0.0
    total_outsourced = 0.0
    for product, row in products.items():
        production = buckets["production"][product]
        outsourced = buckets["outsourcing"][product]
        inventory = buckets["inventory"][product]
        total_sales = sum(buckets["sales"][(channel, product)] for channel in data["channels"])
        total_demand = sum(demand[(channel, product)] for channel in data["channels"])

        if production > f(row, "max_inhouse_units") + tol:
            errors.append(f"production[{product}] exceeds in-house cap")
        if outsourced > f(outsourcing_terms[product], "max_units") + tol:
            errors.append(f"outsourcing[{product}] exceeds supplier cap")
        if outsourced > tol:
            min_order = f(outsourcing_terms[product], "min_order_units")
            multiple = f(outsourcing_terms[product], "order_multiple_units")
            if outsourced + tol < min_order:
                errors.append(f"outsourcing[{product}] is below supplier minimum order")
            lots = outsourced / multiple
            if abs(lots - round(lots)) > tol:
                errors.append(f"outsourcing[{product}] does not follow supplier order multiple")
        expected_inventory = f(row, "initial_inventory_units") + production + outsourced - total_sales
        if not close(inventory, expected_inventory, tol):
            errors.append(f"inventory balance failed for {product}: {inventory} != {expected_inventory}")
        if total_sales + tol < f(row, "min_fill_rate") * total_demand:
            errors.append(f"fill-rate target failed for {product}")
        used_labor += f(row, "labor_hours_per_unit") * production
        used_space += f(row, "warehouse_space_units") * inventory
        total_outsourced += outsourced

    for channel, product in demand:
        if buckets["sales"][(channel, product)] > demand[(channel, product)] + tol:
            errors.append(f"sales[{channel},{product}] exceeds demand")
        min_commitment = data["channel_commitments"].get((channel, product), 0.0)
        if buckets["sales"][(channel, product)] + tol < min_commitment:
            errors.append(f"sales[{channel},{product}] misses channel commitment")

    if used_labor > float(config["labor_capacity_hours"]) + tol:
        errors.append("labor capacity exceeded")
    if used_space > float(config["warehouse_capacity_units"]) + tol:
        errors.append("warehouse capacity exceeded")
    if total_outsourced > float(config["outsourcing_total_units_cap"]) + tol:
        errors.append("total outsourcing cap exceeded")

    for material, row in data["materials"].items():
        used = sum(
            buckets["production"][product] * data["product_materials"].get((product, material), 0.0)
            for product in products
        )
        if used > f(row, "available_units") + tol:
            errors.append(f"material availability exceeded for {material}")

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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    result = evaluate(args.solution, args.env_dir)
    if args.summary_only:
        print(json.dumps({k: result[k] for k in ("feasible", "profit", "error_count", "errors")}, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["feasible"] else 1)


if __name__ == "__main__":
    main()

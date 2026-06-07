#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, f, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    products = data["products"]
    channels = data["channels"]
    demand = data["demand"]
    outsourcing_terms = data["outsourcing"]
    config = data["config"]

    model = Model("IndustryOR_3_easy_foldable_table_plan")
    production = {product: model.addVar(lb=0.0, name=f"production[{product}]") for product in products}
    outsourcing = {product: model.addVar(lb=0.0, name=f"outsourcing[{product}]") for product in products}
    outsource_active = {product: model.addVar(vtype="B", name=f"outsource_active[{product}]") for product in products}
    outsource_lots = {product: model.addVar(vtype="I", lb=0.0, name=f"outsource_lots[{product}]") for product in products}
    inventory = {product: model.addVar(lb=0.0, name=f"inventory[{product}]") for product in products}
    sales = {
        (channel, product): model.addVar(lb=0.0, name=f"sales[{channel},{product}]")
        for channel, product in demand
    }

    revenue = quicksum(
        f(products[product], "sales_price")
        * f(channels[channel], "price_multiplier")
        * sales[channel, product]
        for channel, product in demand
    )
    production_cost = quicksum(
        (
            f(products[product], "raw_material_cost")
            + f(products[product], "labor_hours_per_unit") * float(config["regular_labor_cost_per_hour"])
        )
        * production[product]
        for product in products
    )
    outsourcing_cost = quicksum(
        f(outsourcing_terms[product], "unit_cost") * outsourcing[product]
        for product in products
    )
    holding = quicksum(
        f(products[product], "inventory_holding_cost") * inventory[product]
        for product in products
    )
    model.setObjective(revenue - production_cost - outsourcing_cost - holding, "maximize")

    model.addCons(
        quicksum(f(products[product], "labor_hours_per_unit") * production[product] for product in products)
        <= float(config["labor_capacity_hours"]),
        name="labor_capacity",
    )
    model.addCons(
        quicksum(f(products[product], "warehouse_space_units") * inventory[product] for product in products)
        <= float(config["warehouse_capacity_units"]),
        name="warehouse_capacity",
    )
    model.addCons(
        quicksum(outsourcing[product] for product in products) <= float(config["outsourcing_total_units_cap"]),
        name="total_outsourcing_cap",
    )

    for material, row in data["materials"].items():
        model.addCons(
            quicksum(
                data["product_materials"].get((product, material), 0.0) * production[product]
                for product in products
            )
            <= f(row, "available_units"),
            name=f"material[{material}]",
        )

    for product, row in products.items():
        model.addCons(production[product] <= f(row, "max_inhouse_units"), name=f"inhouse_cap[{product}]")
        model.addCons(outsourcing[product] <= f(outsourcing_terms[product], "max_units") * outsource_active[product], name=f"outsource_cap[{product}]")
        model.addCons(outsourcing[product] >= f(outsourcing_terms[product], "min_order_units") * outsource_active[product], name=f"outsource_min[{product}]")
        model.addCons(
            outsourcing[product] == f(outsourcing_terms[product], "order_multiple_units") * outsource_lots[product],
            name=f"outsource_lot[{product}]",
        )
        total_sales = quicksum(sales[channel, product] for channel in channels)
        total_demand = sum(demand[(channel, product)] for channel in channels)
        model.addCons(
            inventory[product] == f(row, "initial_inventory_units") + production[product] + outsourcing[product] - total_sales,
            name=f"inventory_balance[{product}]",
        )
        model.addCons(total_sales >= f(row, "min_fill_rate") * total_demand, name=f"fill_rate[{product}]")

    for channel, product in demand:
        model.addCons(sales[channel, product] <= demand[(channel, product)], name=f"demand[{channel},{product}]")
        model.addCons(
            sales[channel, product] >= data["channel_commitments"].get((channel, product), 0.0),
            name=f"channel_commitment[{channel},{product}]",
        )

    return model, {"production": production, "outsourcing": outsourcing, "inventory": inventory, "sales": sales}, data


def positive(value: float, tol: float = 1e-7) -> bool:
    return value > tol


def write_solution(path: Path, model: Model, variables: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "product", "channel", "quantity"])
        writer.writeheader()

        def emit(variable: str, product: str, value: float, channel: str = "") -> None:
            if positive(value):
                writer.writerow({"variable": variable, "product": product, "channel": channel, "quantity": f"{value:.10f}"})

        for product in data["products"]:
            emit("production", product, model.getVal(variables["production"][product]))
            emit("outsourcing", product, model.getVal(variables["outsourcing"][product]))
            emit("inventory", product, model.getVal(variables["inventory"][product]))
        for channel, product in data["demand"]:
            emit("sales", product, model.getVal(variables["sales"][channel, product]), channel=channel)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/IndustryOR_3_easy_reference_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=60.0, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, variables, data = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", float(data["config"]["solver_mip_gap"]))
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No reference solution found; status={model.getStatus()}")
    write_solution(args.output, model, variables, data)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(json.dumps({
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "mip_gap": model.getGap(),
        "solution": str(args.output),
        "evaluation_profit": evaluation["profit"],
        "objective_components": evaluation["objective_components"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

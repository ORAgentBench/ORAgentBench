#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    adjusted_labor_hours,
    compute_objective_components,
    evaluate,
    f,
    load_data,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict, dict]:
    data = load_data(env_dir)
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

    model = gp.Model("IndustryOR_12_container_substitution_plan")

    production_index = [(month, plant, product) for month in months for plant, product in plant_products]
    setup_index = [(month, product) for month in months for product in products]
    inventory_index = [(month, product) for month in months for product in products]
    fulfillment_index = [
        (month, channel, demand_product, supply_product)
        for month in months
        for channel in channels
        for demand_product, supply_product in substitutions
        if int(float(substitutions[(demand_product, supply_product)]["allowed"])) == 1
    ]

    regular_production = model.addVars(production_index, lb=0.0, name="regular_production")
    overtime_production = model.addVars(production_index, lb=0.0, name="overtime_production")
    setup = model.addVars(setup_index, vtype=SCIP.BINARY, name="setup")
    fulfillment = model.addVars(fulfillment_index, lb=0.0, name="fulfillment")
    inventory = model.addVars(inventory_index, lb=0.0, name="inventory")

    production_cost = gp.quicksum(
        f(products[product], "base_variable_cost")
        * f(plant_products[(plant, product)], "variable_cost_multiplier")
        * (regular_production[month, plant, product] + overtime_production[month, plant, product])
        for month, plant, product in production_index
    )
    overtime_premium = gp.quicksum(
        float(data["config"]["overtime_premium_per_labor_hour"])
        * (
            f(products[product], "labor_hours_per_unit")
            / f(plant_products[(plant, product)], "labor_efficiency_multiplier")
        )
        * overtime_production[month, plant, product]
        for month, plant, product in production_index
    )
    setup_cost = gp.quicksum(
        f(product_setup[product], "fixed_activation_cost") * setup[month, product]
        for month, product in setup_index
    )
    holding = gp.quicksum(
        f(products[product], "holding_cost_per_unit_month") * inventory[month, product]
        for month, product in inventory_index
    )
    substitution_cost = gp.quicksum(
        f(substitutions[(demand_product, supply_product)], "unit_substitution_cost")
        * fulfillment[month, channel, demand_product, supply_product]
        for month, channel, demand_product, supply_product in fulfillment_index
    )

    model.setObjective(production_cost + overtime_premium + setup_cost + holding + substitution_cost, SCIP.MINIMIZE)

    for month in months:
        for plant, plant_row in plants.items():
            regular_hours = gp.quicksum(
                (
                    f(products[product], "labor_hours_per_unit")
                    / f(plant_products[(plant, product)], "labor_efficiency_multiplier")
                )
                * regular_production[month, plant, product]
                for p2, product in plant_products
                if p2 == plant
            )
            overtime_hours = gp.quicksum(
                (
                    f(products[product], "labor_hours_per_unit")
                    / f(plant_products[(plant, product)], "labor_efficiency_multiplier")
                )
                * overtime_production[month, plant, product]
                for p2, product in plant_products
                if p2 == plant
            )
            av = availability[(month, plant)]
            model.addConstr(
                regular_hours <= f(av, "regular_labor_hours"),
                name=f"regular_labor[{month},{plant}]",
            )
            model.addConstr(
                overtime_hours <= f(av, "overtime_labor_hours"),
                name=f"overtime_labor[{month},{plant}]",
            )

            for p2, product in plant_products:
                if p2 != plant:
                    continue
                pp_row = plant_products[(plant, product)]
                total = regular_production[month, plant, product] + overtime_production[month, plant, product]
                if data["month_pos"][month] < data["month_pos"][pp_row["qualified_from_month"]]:
                    model.addConstr(total == 0.0, name=f"not_qualified_production[{month},{plant},{product}]")
                model.addConstr(
                    total <= f(pp_row, "max_monthly_units") * setup[month, product],
                    name=f"campaign_cap[{month},{plant},{product}]",
                )

            for resin in sorted({row["resin_family"] for row in products.values()}):
                used = gp.quicksum(
                    f(products[product], "resin_kg_per_unit")
                    * (regular_production[month, plant, product] + overtime_production[month, plant, product])
                    for p2, product in plant_products
                    if p2 == plant and products[product]["resin_family"] == resin
                )
                model.addConstr(
                    used <= f(resin_capacity[(month, plant, resin)], "resin_kg_capacity"),
                    name=f"resin_capacity[{month},{plant},{resin}]",
                )

        for channel in channels:
            for product in products:
                allowed_supply = [
                    supply
                    for supply in products
                    if int(float(substitutions[(product, supply)]["allowed"])) == 1
                ]
                total = gp.quicksum(
                    fulfillment[month, channel, product, supply]
                    for supply in allowed_supply
                )
                direct = fulfillment[month, channel, product, product]
                dem = demand[(month, channel, product)]
                rule = service_rules[(channel, product)]
                model.addConstr(total == dem, name=f"demand[{month},{channel},{product}]")
                model.addConstr(
                    direct >= f(rule, "min_direct_fraction") * dem,
                    name=f"direct_fill[{month},{channel},{product}]",
                )
                model.addConstr(
                    total - direct <= f(rule, "max_substitution_fraction") * dem,
                    name=f"substitution_share[{month},{channel},{product}]",
                )

        used_space = gp.LinExpr()
        for product, product_row in products.items():
            previous_inventory = (
                initial_inventory[product]
                if month == months[0]
                else inventory[months[months.index(month) - 1], product]
            )
            made = gp.quicksum(
                regular_production[month, plant, product] + overtime_production[month, plant, product]
                for plant in plants
                if (plant, product) in plant_products
            )
            used = gp.quicksum(
                fulfillment[month, channel, demand_product, product]
                for channel in channels
                for demand_product in products
                if int(float(substitutions[(demand_product, product)]["allowed"])) == 1
            )
            model.addConstr(
                inventory[month, product] == previous_inventory + made - used,
                name=f"inventory_balance[{month},{product}]",
            )
            used_space += f(product_row, "warehouse_space_units") * inventory[month, product]

        model.addConstr(used_space <= warehouse_capacity[month], name=f"warehouse[{month}]")

        for product in products:
            total_product = gp.quicksum(
                regular_production[month, plant, product] + overtime_production[month, plant, product]
                for plant in plants
                if (plant, product) in plant_products
            )
            model.addConstr(
                total_product >= f(product_setup[product], "min_total_units_if_activated") * setup[month, product],
                name=f"setup_minimum[{month},{product}]",
            )

    for row in data["mold_family_capacity"]:
        month = row["month"]
        plant = row["plant_id"]
        family_products = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        model.addConstr(
            gp.quicksum(setup[month, product] for product in family_products) <= f(row, "max_active_products"),
            name=f"mold_family_active[{month},{plant},{row['mold_family']}]",
        )
        model.addConstr(
            gp.quicksum(regular_production[month, plant, product] + overtime_production[month, plant, product] for product in family_products if (plant, product) in plant_products) <= f(row, "max_total_units"),
            name=f"mold_family_units[{month},{plant},{row['mold_family']}]",
        )

    for row in data["resin_purge_rules"]:
        month = row["month"]
        plant = row["plant_id"]
        resin_families = [item.strip() for item in row["resin_families"].split("|") if item.strip()]
        active_resin = {}
        for resin in resin_families:
            active_resin[resin] = model.addVar(vtype=SCIP.BINARY, name=f"active_resin[{month},{plant},{resin}]")
            resin_total = gp.quicksum(regular_production[month, plant, product] + overtime_production[month, plant, product] for product, product_row in products.items() if product_row["resin_family"] == resin and (plant, product) in plant_products)
            model.addConstr(resin_total <= 1000000.0 * active_resin[resin], name=f"resin_active_link[{month},{plant},{resin}]")
        model.addConstr(gp.quicksum(active_resin.values()) <= f(row, "max_active_resin_families"), name=f"resin_purge[{month},{plant}]")

    for row in data["hygiene_campaign_windows"]:
        month = row["month"]
        plant = row["plant_id"]
        channel = row["channel_id"]
        listed_products = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        for product in listed_products:
            if (plant, product) in plant_products:
                model.addConstr(
                    regular_production[month, plant, product] + overtime_production[month, plant, product] >= f(row, "min_direct_fraction_from_plant") * demand[(month, channel, product)],
                    name=f"hygiene_window[{month},{plant},{channel},{product}]",
                )

    for product, product_row in products.items():
        model.addConstr(
            inventory[months[-1], product] >= f(product_row, "terminal_min_inventory_units"),
            name=f"terminal_inventory[{product}]",
        )

    for row in data["contracts"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        contract_months = months[start : end + 1]
        channel = row["channel_id"]
        product = row["product_id"]
        exact = gp.quicksum(
            fulfillment[month, channel, product, product]
            for month in contract_months
        )
        model.addConstr(
            exact >= f(row, "min_exact_fulfillment_units"),
            name=f"contract[{row['contract_id']}]",
        )

    variables = {
        "regular_production": regular_production,
        "overtime_production": overtime_production,
        "setup": setup,
        "fulfillment": fulfillment,
        "inventory": inventory,
        "production_index": production_index,
        "setup_index": setup_index,
        "fulfillment_index": fulfillment_index,
        "inventory_index": inventory_index,
    }
    return model, variables, data


def positive(value: float, tol: float = 1e-7) -> bool:
    return abs(value) > tol


def write_solution(path: Path, variables: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=[
                "variable",
                "month",
                "plant",
                "product",
                "channel",
                "demand_product",
                "supply_product",
                "quantity",
            ],
        )
        writer.writeheader()

        def emit(
            variable: str,
            month: str,
            value: float,
            plant: str = "",
            product: str = "",
            channel: str = "",
            demand_product: str = "",
            supply_product: str = "",
        ) -> None:
            if not positive(value):
                return
            writer.writerow(
                {
                    "variable": variable,
                    "month": month,
                    "plant": plant,
                    "product": product,
                    "channel": channel,
                    "demand_product": demand_product,
                    "supply_product": supply_product,
                    "quantity": f"{value:.10f}",
                }
            )

        for month, plant, product in variables["production_index"]:
            emit(
                "regular_production",
                month,
                variables["regular_production"][month, plant, product].X,
                plant=plant,
                product=product,
            )
            emit(
                "overtime_production",
                month,
                variables["overtime_production"][month, plant, product].X,
                plant=plant,
                product=product,
            )
        for month, product in variables["setup_index"]:
            emit("setup", month, variables["setup"][month, product].X, product=product)

        for month, channel, demand_product, supply_product in variables["fulfillment_index"]:
            emit(
                "fulfillment",
                month,
                variables["fulfillment"][month, channel, demand_product, supply_product].X,
                channel=channel,
                demand_product=demand_product,
                supply_product=supply_product,
            )

        for month, product in variables["inventory_index"]:
            emit("inventory", month, variables["inventory"][month, product].X, product=product)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/IndustryOR_12_reference_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=120.0, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, variables, data = build_model(args.env_dir)
    model.Params.SCIPGap = float(data["config"]["solver_mip_gap"])
    model.Params.TimeLimit = args.time_limit
    if args.quiet:
        model.Params.OutputFlag = 0
    model.optimize()

    if model.SolCount == 0:
        raise RuntimeError(f"No reference solution found; status={model.Status}")

    write_solution(args.output, variables, data)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))

    components = compute_objective_components(data, evaluation_buckets(args.output, data))
    print(
        json.dumps(
            {
                "status": model.Status,
                "objective": model.ObjVal,
                "best_bound": model.ObjBound,
                "mip_gap": model.SCIPGap,
                "solution": str(args.output),
                "evaluation_objective": evaluation["objective"],
                "objective_components": components,
                "diagnostics": evaluation["diagnostics"],
            },
            indent=2,
            sort_keys=True,
        )
    )


def evaluation_buckets(path: Path, data: dict) -> dict:
    from evaluate_solution import parse_solution

    parsed = parse_solution(path, data)
    if parsed["errors"]:
        raise RuntimeError(parsed["errors"])
    return parsed["buckets"]


if __name__ == "__main__":
    main()

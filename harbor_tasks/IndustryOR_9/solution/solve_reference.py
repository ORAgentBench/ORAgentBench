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

from evaluate_solution import DEFAULT_ENV_DIR, compute_objective_components, evaluate, f, load_data, plant_labor_hours


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict, dict]:
    data = load_data(env_dir)
    months = data["months"]
    products = data["products"]
    families = data["families"]
    plants = data["plants"]
    suppliers = data["suppliers"]
    channels = data["channels"]
    materials = data["materials"]
    plant_products = data["plant_products"]
    supplier_terms = data["supplier_terms"]

    model = gp.Model("IndustryOR_9_haus_toys_catalog_plan")

    production_index = [(month, plant, product) for month in months for plant, product in plant_products]
    supplier_use_index = [(month, supplier) for month in months for supplier in suppliers]
    outsource_index = [(month, supplier, product) for month in months for supplier, product in supplier_terms]
    sales_index = list(data["demand"].keys())
    inventory_index = [(month, product) for month in months for product in products]

    family_active = model.addVars(list(families), vtype=SCIP.BINARY, name="family_active")
    product_launch = model.addVars(list(products), vtype=SCIP.BINARY, name="product_launch")
    plant_setup = model.addVars(production_index, vtype=SCIP.BINARY, name="plant_setup")
    plant_product_used = model.addVars(list(plant_products), vtype=SCIP.BINARY, name="plant_product_used")
    supplier_use = model.addVars(supplier_use_index, vtype=SCIP.BINARY, name="supplier_use")
    production = model.addVars(production_index, lb=0.0, name="production")
    outsourcing = model.addVars(outsource_index, lb=0.0, name="outsourcing")
    sales = model.addVars(sales_index, lb=0.0, name="sales")
    backorder = model.addVars(sales_index, lb=0.0, name="backorder")
    inventory = model.addVars(inventory_index, lb=0.0, name="inventory")

    revenue = gp.quicksum(
        f(products[product], "sales_price")
        * f(channels[channel], "price_multiplier")
        * sales[month, channel, product]
        for month, channel, product in sales_index
    )
    material_cost = gp.quicksum(
        f(data["material_availability"][(month, material)], "unit_cost")
        * f(data["product_materials"][(product, material)], "units_per_inhouse_unit")
        * production[month, plant, product]
        for month, plant, product in production_index
        for material in materials
        if (product, material) in data["product_materials"]
    )
    labor_cost = gp.quicksum(
        f(plants[plant], "labor_cost_per_hour")
        * (
            f(products[product], "direct_labor_hours")
            / f(plant_products[(plant, product)], "productivity_multiplier")
        )
        * production[month, plant, product]
        for month, plant, product in production_index
    )
    plant_overhead = gp.quicksum(
        f(plants[plant], "fixed_monthly_overhead")
        for month in months
        for plant in plants
    )
    setup_cost = gp.quicksum(
        f(plant_products[(plant, product)], "setup_cost_per_month")
        * plant_setup[month, plant, product]
        for month, plant, product in production_index
    )
    launch_cost = gp.quicksum(
        f(products[product], "launch_fixed_cost") * product_launch[product]
        for product in products
    )
    outsourcing_cost = gp.quicksum(
        f(supplier_terms[(supplier, product)], "unit_cost")
        * outsourcing[month, supplier, product]
        for month, supplier, product in outsource_index
    )
    supplier_fixed = gp.quicksum(
        f(suppliers[supplier], "fixed_monthly_cost_if_used")
        * supplier_use[month, supplier]
        for month, supplier in supplier_use_index
    )
    holding = gp.quicksum(
        f(products[product], "inventory_holding_cost") * inventory[month, product]
        for month, product in inventory_index
    )
    backorder_cost = gp.quicksum(
        f(products[product], "backorder_cost")
        * f(channels[channel], "backorder_penalty_multiplier")
        * backorder[month, channel, product]
        for month, channel, product in sales_index
    )

    model.setObjective(
        revenue
        - material_cost
        - labor_cost
        - plant_overhead
        - setup_cost
        - launch_cost
        - outsourcing_cost
        - supplier_fixed
        - holding
        - backorder_cost,
        SCIP.MAXIMIZE,
    )

    config = data["config"]

    model.addConstr(
        gp.quicksum(product_launch[product] for product in products) >= float(config["min_launched_products"]),
        name="min_launched_products",
    )
    model.addConstr(
        gp.quicksum(family_active[family] for family in families) >= float(config["min_active_families"]),
        name="min_active_families",
    )

    for product, product_row in products.items():
        family = product_row["family_id"]
        model.addConstr(product_launch[product] <= family_active[family], name=f"launch_family_link[{product}]")

    for family in families:
        family_products = [
            product
            for product, product_row in products.items()
            if product_row["family_id"] == family
        ]
        model.addConstr(
            family_active[family] <= gp.quicksum(product_launch[product] for product in family_products),
            name=f"family_requires_product[{family}]",
        )

    for row in data["family_policy"]:
        lhs = row["lhs_family"]
        rhs = row["rhs_family"]
        if row["policy_type"] == "mutual_exclusion":
            model.addConstr(family_active[lhs] + family_active[rhs] <= 1, name=row["policy_id"])
        elif row["policy_type"] == "implication":
            model.addConstr(family_active[lhs] <= family_active[rhs], name=row["policy_id"])
        elif row["policy_type"] == "horizon_quantity_cap":
            lhs_products = [
                product
                for product, product_row in products.items()
                if product_row["family_id"] == lhs
            ]
            rhs_products = [
                product
                for product, product_row in products.items()
                if product_row["family_id"] == rhs
            ]
            lhs_supply = gp.quicksum(
                production[month, plant, product]
                for month in months
                for plant, product in plant_products
                if product in lhs_products
            ) + gp.quicksum(
                outsourcing[month, supplier, product]
                for month in months
                for supplier, product in supplier_terms
                if product in lhs_products
            )
            rhs_supply = gp.quicksum(
                production[month, plant, product]
                for month in months
                for plant, product in plant_products
                if product in rhs_products
            ) + gp.quicksum(
                outsourcing[month, supplier, product]
                for month in months
                for supplier, product in supplier_terms
                if product in rhs_products
            )
            model.addConstr(lhs_supply <= float(row["ratio"]) * rhs_supply, name=row["policy_id"])

    for month in months:
        for plant, plant_row in plants.items():
            av = f(data["availability"][(month, plant)], "labor_capacity_factor")
            model.addConstr(
                gp.quicksum(
                    plant_setup[month, plant, product]
                    for p2, product in plant_products
                    if p2 == plant
                )
                <= f(plant_row, "max_setup_campaigns"),
                name=f"setup_cap[{month},{plant}]",
            )
            model.addConstr(
                gp.quicksum(
                    (
                        f(products[product], "direct_labor_hours")
                        / f(plant_products[(plant, product)], "productivity_multiplier")
                    )
                    * production[month, plant, product]
                    for p2, product in plant_products
                    if p2 == plant
                )
                <= f(plant_row, "monthly_labor_hours") * av,
                name=f"labor_cap[{month},{plant}]",
            )

            for p2, product in plant_products:
                if p2 != plant:
                    continue
                pp_row = plant_products[(plant, product)]
                if data["month_pos"][month] < data["month_pos"][pp_row["qualified_from_month"]]:
                    model.addConstr(plant_setup[month, plant, product] == 0.0, name=f"not_qualified[{month},{plant},{product}]")
                model.addConstr(
                    plant_setup[month, plant, product] <= product_launch[product],
                    name=f"setup_launch[{month},{plant},{product}]",
                )
                model.addConstr(
                    production[month, plant, product]
                    <= f(pp_row, "max_monthly_units") * av * plant_setup[month, plant, product],
                    name=f"production_max[{month},{plant},{product}]",
                )
                model.addConstr(
                    production[month, plant, product]
                    >= f(pp_row, "min_batch_units_if_produced") * plant_setup[month, plant, product],
                    name=f"production_min[{month},{plant},{product}]",
                )
                model.addConstr(
                    plant_setup[month, plant, product] <= plant_product_used[plant, product],
                    name=f"plant_product_used_link[{month},{plant},{product}]",
                )

        for material in materials:
            model.addConstr(
                gp.quicksum(
                    f(data["product_materials"][(product, material)], "units_per_inhouse_unit")
                    * production[month, plant, product]
                    for plant, product in plant_products
                    if (product, material) in data["product_materials"]
                )
                <= f(data["material_availability"][(month, material)], "available_units"),
                name=f"material_cap[{month},{material}]",
            )

        for supplier in suppliers:
            total_out = gp.quicksum(
                outsourcing[month, supplier, product]
                for s2, product in supplier_terms
                if s2 == supplier
            )
            cap = data["supplier_capacity"][(month, supplier)]
            model.addConstr(
                total_out <= f(cap, "total_monthly_capacity") * supplier_use[month, supplier],
                name=f"supplier_cap[{month},{supplier}]",
            )
            model.addConstr(
                total_out >= f(cap, "min_monthly_units_if_used") * supplier_use[month, supplier],
                name=f"supplier_min[{month},{supplier}]",
            )
            for s2, product in supplier_terms:
                if s2 != supplier:
                    continue
                term = supplier_terms[(supplier, product)]
                if int(float(term["allowed"])) == 0 or data["month_pos"][month] < data["month_pos"][term["qualified_from_month"]]:
                    model.addConstr(outsourcing[month, supplier, product] == 0.0, name=f"supplier_not_qualified[{month},{supplier},{product}]")
                model.addConstr(
                    outsourcing[month, supplier, product]
                    <= f(term, "monthly_product_capacity") * supplier_use[month, supplier],
                    name=f"supplier_product_cap[{month},{supplier},{product}]",
                )
                model.addConstr(
                    outsourcing[month, supplier, product]
                    <= f(term, "monthly_product_capacity") * product_launch[product],
                    name=f"supplier_product_launch[{month},{supplier},{product}]",
                )

        for product, product_row in products.items():
            previous_inventory = (
                data["initial_inventory"][product] * product_launch[product]
                if month == months[0]
                else inventory[months[months.index(month) - 1], product]
            )
            made = gp.quicksum(
                production[month, plant, product]
                for plant in plants
                if (plant, product) in plant_products
            )
            outsourced = gp.quicksum(
                outsourcing[month, supplier, product]
                for supplier in suppliers
                if (supplier, product) in supplier_terms
            )
            sold = gp.quicksum(sales[month, channel, product] for channel in channels)
            model.addConstr(
                inventory[month, product] == previous_inventory + made + outsourced - sold,
                name=f"inventory_balance[{month},{product}]",
            )

        model.addConstr(
            gp.quicksum(
                f(products[product], "warehouse_space_units") * inventory[month, product]
                for product in products
            )
            <= data["warehouse_capacity"][month],
            name=f"warehouse_cap[{month}]",
        )

        for channel in channels:
            for product in products:
                previous_backorder = (
                    0.0
                    if month == months[0]
                    else backorder[months[months.index(month) - 1], channel, product]
                )
                launched_demand = data["demand"][(month, channel, product)] * product_launch[product]
                model.addConstr(
                    backorder[month, channel, product]
                    == previous_backorder + launched_demand - sales[month, channel, product],
                    name=f"backorder_balance[{month},{channel},{product}]",
                )
                model.addConstr(
                    backorder[month, channel, product]
                    <= f(data["service_rules"][(channel, product)], "max_monthly_backorder_fraction")
                    * launched_demand,
                    name=f"monthly_backorder[{month},{channel},{product}]",
                )

    for plant, product in plant_products:
        model.addConstr(
            plant_product_used[plant, product] <= gp.quicksum(plant_setup[month, plant, product] for month in months),
            name=f"plant_product_used_reverse[{plant},{product}]",
        )

    for rule in data["product_resilience_rules"]:
        product = rule["product_id"]
        eligible_plants = [plant for plant in plants if (plant, product) in plant_products]
        model.addConstr(
            gp.quicksum(plant_product_used[plant, product] for plant in eligible_plants)
            >= f(rule, "min_distinct_plants") * product_launch[product],
            name=f"product_resilience[{product}]",
        )

    for product, product_row in products.items():
        total_outsourced = gp.quicksum(
            outsourcing[month, supplier, product]
            for month in months
            for supplier in suppliers
            if (supplier, product) in supplier_terms
        )
        total_sales = gp.quicksum(sales[month, channel, product] for month in months for channel in channels)
        model.addConstr(
            total_outsourced <= f(product_row, "max_horizon_outsource_share") * total_sales,
            name=f"outsource_share[{product}]",
        )
        model.addConstr(
            inventory[months[-1], product] >= f(product_row, "terminal_min_inventory") * product_launch[product],
            name=f"terminal_inventory[{product}]",
        )

    for channel in channels:
        for product in products:
            total_sales = gp.quicksum(sales[month, channel, product] for month in months)
            total_launched_demand = sum(data["demand"][(month, channel, product)] for month in months) * product_launch[product]
            model.addConstr(
                total_sales
                >= f(data["service_rules"][(channel, product)], "min_horizon_fill_rate") * total_launched_demand,
                name=f"horizon_fill[{channel},{product}]",
            )
            model.addConstr(
                backorder[months[-1], channel, product] == 0.0,
                name=f"terminal_backorder[{channel},{product}]",
            )

    for row in data["fulfillment_windows"]:
        month = row["month"]
        channel = row["channel_id"]
        product = row["product_id"]
        model.addConstr(
            sales[month, channel, product]
            >= f(row, "min_sales_fraction_of_current_demand")
            * data["demand"][(month, channel, product)]
            * product_launch[product],
            name=f"fulfillment_window[{month},{channel},{product}]",
        )

    variables = {
        "family_active": family_active,
        "product_launch": product_launch,
        "plant_setup": plant_setup,
        "supplier_use": supplier_use,
        "production": production,
        "outsourcing": outsourcing,
        "sales": sales,
        "backorder": backorder,
        "inventory": inventory,
    }
    return model, variables, data


def positive(value: float, tol: float = 1e-7) -> bool:
    return abs(value) > tol


def write_solution(path: Path, variables: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    months = data["months"]
    products = data["products"]
    families = data["families"]
    channels = data["channels"]
    plants = data["plants"]
    suppliers = data["suppliers"]
    plant_products = data["plant_products"]
    supplier_terms = data["supplier_terms"]

    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["variable", "month", "product", "plant", "supplier", "channel", "family", "quantity"],
        )
        writer.writeheader()

        def emit(
            variable: str,
            value: float,
            month: str = "",
            product: str = "",
            plant: str = "",
            supplier: str = "",
            channel: str = "",
            family: str = "",
        ) -> None:
            if not positive(value):
                return
            writer.writerow(
                {
                    "variable": variable,
                    "month": month,
                    "product": product,
                    "plant": plant,
                    "supplier": supplier,
                    "channel": channel,
                    "family": family,
                    "quantity": f"{value:.10f}",
                }
            )

        for family in families:
            emit("family_active", variables["family_active"][family].X, family=family)
        for product in products:
            emit("product_launch", variables["product_launch"][product].X, product=product)
        for month in months:
            for plant, product in plant_products:
                emit("plant_setup", variables["plant_setup"][month, plant, product].X, month=month, product=product, plant=plant)
                emit("production", variables["production"][month, plant, product].X, month=month, product=product, plant=plant)
            for supplier in suppliers:
                emit("supplier_use", variables["supplier_use"][month, supplier].X, month=month, supplier=supplier)
            for supplier, product in supplier_terms:
                emit("outsourcing", variables["outsourcing"][month, supplier, product].X, month=month, product=product, supplier=supplier)
            for channel in channels:
                for product in products:
                    emit("sales", variables["sales"][month, channel, product].X, month=month, product=product, channel=channel)
                    emit("backorder", variables["backorder"][month, channel, product].X, month=month, product=product, channel=channel)
            for product in products:
                emit("inventory", variables["inventory"][month, product].X, month=month, product=product)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/IndustryOR_9_reference_solution.csv"), type=Path)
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

    print(
        json.dumps(
            {
                "status": model.Status,
                "objective": model.ObjVal,
                "best_bound": model.ObjBound,
                "mip_gap": model.SCIPGap,
                "solution": str(args.output),
                "evaluation_profit": evaluation["profit"],
                "objective_components": evaluation["objective_components"],
                "model_size": {
                    "variables": model.NumVars,
                    "binary_variables": model.NumBinVars,
                    "constraints": model.NumConstrs,
                },
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

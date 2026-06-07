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

from evaluate_solution import DEFAULT_ENV_DIR, compute_objective_components, evaluate, f, labor_hours, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict, dict]:
    data = load_data(env_dir)
    months = data["months"]
    products = data["products"]
    channels = data["channels"]
    plants = data["plants"]
    plant_products = data["plant_products"]
    availability = data["availability"]
    suppliers = data["suppliers"]
    supplier_capacity = data["supplier_capacity"]
    supplier_terms = data["supplier_terms"]
    demand = data["demand"]
    initial_inventory = data["initial_inventory"]
    warehouse_capacity = data["warehouse_capacity"]
    service_rules = data["service_rules"]

    model = gp.Model("IndustryOR_3_foldable_table_sop")

    plant_month_index = [(month, plant) for month in months for plant in plants]
    production_index = [(month, plant, product) for month in months for plant, product in plant_products]
    supplier_use_index = [(month, supplier) for month in months for supplier in suppliers]
    outsource_index = [(month, supplier, product) for month in months for supplier, product in supplier_terms]
    sales_index = list(demand.keys())
    inventory_index = [(month, product) for month in months for product in products]

    workforce = model.addVars(plant_month_index, vtype=SCIP.INTEGER, lb=0.0, name="workforce")
    hire = model.addVars(plant_month_index, vtype=SCIP.INTEGER, lb=0.0, name="hire")
    fire = model.addVars(plant_month_index, vtype=SCIP.INTEGER, lb=0.0, name="fire")
    regular_production = model.addVars(production_index, lb=0.0, name="regular_production")
    overtime_production = model.addVars(production_index, lb=0.0, name="overtime_production")
    setup = model.addVars(production_index, vtype=SCIP.BINARY, name="setup")
    supplier_use = model.addVars(supplier_use_index, vtype=SCIP.BINARY, name="supplier_use")
    outsourcing = model.addVars(outsource_index, lb=0.0, name="outsourcing")
    sales = model.addVars(sales_index, lb=0.0, name="sales")
    backorder = model.addVars(sales_index, lb=0.0, name="backorder")
    inventory = model.addVars(inventory_index, lb=0.0, name="inventory")

    config = data["config"]

    revenue = gp.quicksum(
        f(products[product], "sales_price")
        * f(channels[channel], "price_multiplier")
        * sales[month, channel, product]
        for month, channel, product in sales_index
    )
    regular_wages = gp.quicksum(
        float(config["regular_wage_per_hour"])
        * float(config["regular_hours_per_worker_month"])
        * workforce[month, plant]
        for month, plant in plant_month_index
    )
    overtime_wages = gp.quicksum(
        float(config["overtime_wage_per_hour"])
        * (
            f(products[product], "labor_hours_per_unit")
            / f(plant_products[(plant, product)], "productivity_multiplier")
        )
        * overtime_production[month, plant, product]
        for month, plant, product in production_index
    )
    raw_material = gp.quicksum(
        f(products[product], "raw_material_cost")
        * f(plants[plant], "raw_material_cost_multiplier")
        * (regular_production[month, plant, product] + overtime_production[month, plant, product])
        for month, plant, product in production_index
    )
    hiring = gp.quicksum(
        f(plants[plant], "hire_cost") * hire[month, plant]
        for month, plant in plant_month_index
    )
    firing = gp.quicksum(
        f(plants[plant], "fire_cost") * fire[month, plant]
        for month, plant in plant_month_index
    )
    plant_overhead = gp.quicksum(
        f(plants[plant], "fixed_monthly_overhead")
        for month in months
        for plant in plants
    )
    setup_cost = gp.quicksum(
        f(plant_products[(plant, product)], "setup_cost_per_month") * setup[month, plant, product]
        for month, plant, product in production_index
    )
    outsource_cost = gp.quicksum(
        f(supplier_terms[(supplier, product)], "unit_cost") * outsourcing[month, supplier, product]
        for month, supplier, product in outsource_index
    )
    supplier_fixed = gp.quicksum(
        f(suppliers[supplier], "fixed_monthly_cost_if_used") * supplier_use[month, supplier]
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
        - regular_wages
        - overtime_wages
        - raw_material
        - hiring
        - firing
        - plant_overhead
        - setup_cost
        - outsource_cost
        - supplier_fixed
        - holding
        - backorder_cost,
        SCIP.MAXIMIZE,
    )

    regular_hours_per_worker = float(config["regular_hours_per_worker_month"])
    overtime_hours_per_worker = float(config["max_overtime_hours_per_worker_month"])

    for month_idx, month in enumerate(months):
        for plant, plant_row in plants.items():
            previous = (
                f(plant_row, "initial_workforce")
                if month_idx == 0
                else workforce[months[month_idx - 1], plant]
            )
            model.addConstr(
                workforce[month, plant] == previous + hire[month, plant] - fire[month, plant],
                name=f"workforce_balance[{month},{plant}]",
            )
            model.addConstr(workforce[month, plant] >= f(plant_row, "min_workforce"))
            model.addConstr(workforce[month, plant] <= f(plant_row, "max_workforce"))
            model.addConstr(hire[month, plant] <= f(plant_row, "max_hires_per_month"))
            model.addConstr(fire[month, plant] <= f(plant_row, "max_fires_per_month"))

            regular_used = gp.quicksum(
                (
                    f(products[product], "labor_hours_per_unit")
                    / f(plant_products[(plant, product)], "productivity_multiplier")
                )
                * regular_production[month, plant, product]
                for p2, product in plant_products
                if p2 == plant
            )
            overtime_used = gp.quicksum(
                (
                    f(products[product], "labor_hours_per_unit")
                    / f(plant_products[(plant, product)], "productivity_multiplier")
                )
                * overtime_production[month, plant, product]
                for p2, product in plant_products
                if p2 == plant
            )
            av = availability[(month, plant)]
            model.addConstr(
                regular_used
                <= workforce[month, plant]
                * regular_hours_per_worker
                * f(plant_row, "regular_efficiency")
                * f(av, "regular_capacity_factor"),
                name=f"regular_labor[{month},{plant}]",
            )
            model.addConstr(
                overtime_used
                <= workforce[month, plant]
                * overtime_hours_per_worker
                * f(plant_row, "overtime_efficiency")
                * f(av, "overtime_capacity_factor"),
                name=f"overtime_labor[{month},{plant}]",
            )

            for p2, product in plant_products:
                if p2 != plant:
                    continue
                pp_row = plant_products[(plant, product)]
                total = regular_production[month, plant, product] + overtime_production[month, plant, product]
                if data["month_pos"][month] < data["month_pos"][pp_row["qualified_from_month"]]:
                    model.addConstr(setup[month, plant, product] == 0.0)
                model.addConstr(
                    total
                    <= f(pp_row, "max_monthly_units")
                    * f(av, "regular_capacity_factor")
                    * setup[month, plant, product],
                    name=f"campaign_max[{month},{plant},{product}]",
                )
                model.addConstr(
                    total
                    >= f(pp_row, "min_batch_units_if_produced") * setup[month, plant, product],
                    name=f"campaign_min[{month},{plant},{product}]",
                )

        for supplier in suppliers:
            total_out = gp.quicksum(
                outsourcing[month, supplier, product]
                for s2, product in supplier_terms
                if s2 == supplier
            )
            cap = supplier_capacity[(month, supplier)]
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
                    model.addConstr(outsourcing[month, supplier, product] == 0.0)
                model.addConstr(
                    outsourcing[month, supplier, product]
                    <= f(term, "monthly_product_capacity") * supplier_use[month, supplier],
                    name=f"supplier_product_cap[{month},{supplier},{product}]",
                )

        for product, product_row in products.items():
            previous_inventory = (
                data["initial_inventory"][product]
                if month_idx == 0
                else inventory[months[month_idx - 1], product]
            )
            made = gp.quicksum(
                regular_production[month, plant, product] + overtime_production[month, plant, product]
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
            <= warehouse_capacity[month],
            name=f"warehouse_capacity[{month}]",
        )

        for channel in channels:
            for product in products:
                previous_backorder = (
                    0.0
                    if month_idx == 0
                    else backorder[months[month_idx - 1], channel, product]
                )
                dem = demand[(month, channel, product)]
                model.addConstr(
                    backorder[month, channel, product]
                    == previous_backorder + dem - sales[month, channel, product],
                    name=f"backorder_balance[{month},{channel},{product}]",
                )
                model.addConstr(
                    backorder[month, channel, product]
                    <= f(service_rules[(channel, product)], "max_monthly_backorder_fraction") * dem,
                    name=f"monthly_service[{month},{channel},{product}]",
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
            inventory[months[-1], product] >= f(product_row, "terminal_min_inventory"),
            name=f"terminal_inventory[{product}]",
        )

    for channel in channels:
        for product in products:
            total_sales = gp.quicksum(sales[month, channel, product] for month in months)
            total_demand = sum(demand[(month, channel, product)] for month in months)
            model.addConstr(
                total_sales
                >= f(service_rules[(channel, product)], "min_horizon_fill_rate") * total_demand,
                name=f"horizon_fill[{channel},{product}]",
            )
            model.addConstr(
                backorder[months[-1], channel, product] == 0.0,
                name=f"terminal_backorder[{channel},{product}]",
            )

    for row in data["promotion_commitments"]:
        month = row["month"]
        channel = row["channel_id"]
        product = row["product_id"]
        model.addConstr(
            sales[month, channel, product] >= f(row, "min_sales_fraction_of_current_demand") * demand[(month, channel, product)],
            name=f"promotion_commitment[{month},{channel},{product}]",
        )

    for row in data["warehouse_zone_capacity_rules"]:
        month = row["month"]
        products_in_zone = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        model.addConstr(
            gp.quicksum(f(products[product], "warehouse_space_units") * inventory[month, product] for product in products_in_zone) <= f(row, "max_space_units"),
            name=f"warehouse_zone[{month},{row['zone_id']}]",
        )

    for row in data["family_changeover_budget"]:
        month = row["month"]
        plant = row["plant_id"]
        products_in_family = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        model.addConstr(
            gp.quicksum(setup[month, plant, product] for product in products_in_family if (plant, product) in plant_products) <= f(row, "max_active_campaigns"),
            name=f"family_changeover[{month},{plant},{row['family_id']}]",
        )

    for row in data["fulfillment_windows"]:
        month = row["month"]
        channel = row["channel_id"]
        product = row["product_id"]
        model.addConstr(
            sales[month, channel, product]
            >= f(row, "min_sales_fraction_of_current_demand") * demand[(month, channel, product)],
            name=f"fulfillment_window[{month},{channel},{product}]",
        )

    variables = {
        "workforce": workforce,
        "hire": hire,
        "fire": fire,
        "regular_production": regular_production,
        "overtime_production": overtime_production,
        "setup": setup,
        "supplier_use": supplier_use,
        "outsourcing": outsourcing,
        "sales": sales,
        "backorder": backorder,
        "inventory": inventory,
    }
    return model, variables, data


def positive(value: float, tol: float = 1e-5) -> bool:
    return value > tol


def write_solution(path: Path, variables: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    months = data["months"]
    products = data["products"]
    channels = data["channels"]
    plants = data["plants"]
    plant_products = data["plant_products"]
    suppliers = data["suppliers"]
    supplier_terms = data["supplier_terms"]

    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["variable", "month", "product", "plant", "supplier", "channel", "quantity"],
        )
        writer.writeheader()

        def emit(variable: str, month: str, value: float, product: str = "", plant: str = "", supplier: str = "", channel: str = "") -> None:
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
                    "quantity": f"{value:.10f}",
                }
            )

        for month in months:
            for plant in plants:
                emit("workforce", month, variables["workforce"][month, plant].X, plant=plant)
                emit("hire", month, variables["hire"][month, plant].X, plant=plant)
                emit("fire", month, variables["fire"][month, plant].X, plant=plant)
            for plant, product in plant_products:
                emit("regular_production", month, variables["regular_production"][month, plant, product].X, product=product, plant=plant)
                emit("overtime_production", month, variables["overtime_production"][month, plant, product].X, product=product, plant=plant)
                emit("setup", month, variables["setup"][month, plant, product].X, product=product, plant=plant)
            for supplier in suppliers:
                emit("supplier_use", month, variables["supplier_use"][month, supplier].X, supplier=supplier)
            for supplier, product in supplier_terms:
                emit("outsourcing", month, variables["outsourcing"][month, supplier, product].X, product=product, supplier=supplier)
            for channel in channels:
                for product in products:
                    emit("sales", month, variables["sales"][month, channel, product].X, product=product, channel=channel)
                    emit("backorder", month, variables["backorder"][month, channel, product].X, product=product, channel=channel)
            for product in products:
                emit("inventory", month, variables["inventory"][month, product].X, product=product)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/IndustryOR_3_reference_solution.csv"), type=Path)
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
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

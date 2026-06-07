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
    campaign_cap,
    evaluate,
    f,
    load_data,
    production_hours,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict, dict]:
    data = load_data(env_dir)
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

    model = gp.Model("IndustryOR_6_contract_assembly_plan")

    production_index = [(quarter, cell, product) for quarter in quarters for cell, product in cell_products]
    material_index = [(quarter, material) for quarter in quarters for material in materials]
    supplier_use_index = [(quarter, supplier) for quarter in quarters for supplier in suppliers]
    subcontract_index = [(quarter, supplier, product) for quarter in quarters for supplier, product in supplier_terms]
    inventory_index = [(quarter, product) for quarter in quarters for product in products]
    service_index = list(demand.keys())

    regular_production = model.addVars(production_index, lb=0.0, name="regular_production")
    overtime_production = model.addVars(production_index, lb=0.0, name="overtime_production")
    setup = model.addVars(production_index, vtype=SCIP.BINARY, name="setup")
    procure_material = model.addVars(material_index, lb=0.0, name="procure_material")
    supplier_use = model.addVars(supplier_use_index, vtype=SCIP.BINARY, name="supplier_use")
    subcontract = model.addVars(subcontract_index, lb=0.0, name="subcontract")
    ship = model.addVars(service_index, lb=0.0, name="ship")
    backlog = model.addVars(service_index, lb=0.0, name="backlog")
    inventory = model.addVars(inventory_index, lb=0.0, name="inventory")

    conversion = gp.quicksum(
        f(products[product], "conversion_cost_per_unit")
        * f(cell_products[(cell, product)], "conversion_cost_multiplier")
        * (regular_production[quarter, cell, product] + overtime_production[quarter, cell, product])
        for quarter, cell, product in production_index
    )
    overtime_cost = gp.quicksum(
        f(cells[cell], "hourly_overtime_premium")
        * (
            f(products[product], "processing_hours_per_unit")
            / f(cell_products[(cell, product)], "labor_efficiency_multiplier")
        )
        * overtime_production[quarter, cell, product]
        for quarter, cell, product in production_index
    )
    material_cost = gp.quicksum(
        f(materials[material], "cost_per_unit") * procure_material[quarter, material]
        for quarter, material in material_index
    )
    cell_fixed = gp.quicksum(
        f(cells[cell], "fixed_operating_cost_per_quarter")
        for quarter in quarters
        for cell in cells
    )
    setup_cost = gp.quicksum(
        f(cell_products[(cell, product)], "setup_cost_per_quarter") * setup[quarter, cell, product]
        for quarter, cell, product in production_index
    )
    subcontract_cost = gp.quicksum(
        f(supplier_terms[(supplier, product)], "unit_cost") * subcontract[quarter, supplier, product]
        for quarter, supplier, product in subcontract_index
    )
    supplier_fixed = gp.quicksum(
        f(suppliers[supplier], "fixed_cost_per_quarter_if_used") * supplier_use[quarter, supplier]
        for quarter, supplier in supplier_use_index
    )
    holding = gp.quicksum(
        f(products[product], "holding_cost_per_unit_quarter") * inventory[quarter, product]
        for quarter, product in inventory_index
    )
    delay = gp.quicksum(
        f(products[product], "delay_penalty_per_unit_quarter")
        * f(customers[customer], "delay_penalty_multiplier")
        * backlog[quarter, customer, product]
        for quarter, customer, product in service_index
    )

    model.setObjective(
        conversion
        + overtime_cost
        + material_cost
        + cell_fixed
        + setup_cost
        + subcontract_cost
        + supplier_fixed
        + holding
        + delay,
        SCIP.MINIMIZE,
    )

    for quarter in quarters:
        for cell, cell_row in cells.items():
            regular_hours = gp.quicksum(
                (
                    f(products[product], "processing_hours_per_unit")
                    / f(cell_products[(cell, product)], "labor_efficiency_multiplier")
                )
                * regular_production[quarter, cell, product]
                for c2, product in cell_products
                if c2 == cell
            )
            overtime_hours = gp.quicksum(
                (
                    f(products[product], "processing_hours_per_unit")
                    / f(cell_products[(cell, product)], "labor_efficiency_multiplier")
                )
                * overtime_production[quarter, cell, product]
                for c2, product in cell_products
                if c2 == cell
            )
            av = availability[(quarter, cell)]
            model.addConstr(
                regular_hours <= f(cell_row, "regular_hours_per_quarter") * f(av, "regular_capacity_factor"),
                name=f"regular_hours[{quarter},{cell}]",
            )
            model.addConstr(
                overtime_hours <= f(cell_row, "overtime_hours_per_quarter") * f(av, "overtime_capacity_factor"),
                name=f"overtime_hours[{quarter},{cell}]",
            )

        for cell, product in cell_products:
            cp_row = cell_products[(cell, product)]
            total = regular_production[quarter, cell, product] + overtime_production[quarter, cell, product]
            if data["quarter_pos"][quarter] < data["quarter_pos"][cp_row["qualified_from_quarter"]]:
                model.addConstr(setup[quarter, cell, product] == 0.0)
            model.addConstr(
                total <= campaign_cap(data, quarter, cell, product) * setup[quarter, cell, product],
                name=f"campaign_cap[{quarter},{cell},{product}]",
            )
            model.addConstr(
                total >= f(cp_row, "min_batch_units_if_setup") * setup[quarter, cell, product],
                name=f"campaign_min[{quarter},{cell},{product}]",
            )

        for material in materials:
            consumed = gp.quicksum(
                bom[(product, material)]
                * (regular_production[quarter, cell, product] + overtime_production[quarter, cell, product])
                for cell, product in cell_products
            )
            model.addConstr(
                procure_material[quarter, material] == consumed,
                name=f"material_balance[{quarter},{material}]",
            )
            model.addConstr(
                procure_material[quarter, material] <= f(material_supply[(quarter, material)], "max_available_units"),
                name=f"material_supply[{quarter},{material}]",
            )

        for supplier in suppliers:
            total = gp.quicksum(
                subcontract[quarter, supplier, product]
                for s2, product in supplier_terms
                if s2 == supplier
            )
            cap = supplier_capacity[(quarter, supplier)]
            model.addConstr(
                total <= f(cap, "total_capacity_units") * supplier_use[quarter, supplier],
                name=f"supplier_cap[{quarter},{supplier}]",
            )
            model.addConstr(
                total >= f(cap, "min_units_if_used") * supplier_use[quarter, supplier],
                name=f"supplier_min[{quarter},{supplier}]",
            )
            for s2, product in supplier_terms:
                if s2 != supplier:
                    continue
                term = supplier_terms[(supplier, product)]
                if int(float(term["allowed"])) == 0 or data["quarter_pos"][quarter] < data["quarter_pos"][term["qualified_from_quarter"]]:
                    model.addConstr(subcontract[quarter, supplier, product] == 0.0)
                model.addConstr(
                    subcontract[quarter, supplier, product]
                    <= f(term, "quarter_product_capacity") * supplier_use[quarter, supplier],
                    name=f"supplier_product_cap[{quarter},{supplier},{product}]",
                )

    for q_idx, quarter in enumerate(quarters):
        for product, product_row in products.items():
            previous_inventory = initial_inventory[product] if q_idx == 0 else inventory[quarters[q_idx - 1], product]
            made = gp.quicksum(
                regular_production[quarter, cell, product] + overtime_production[quarter, cell, product]
                for cell in cells
                if (cell, product) in cell_products
            )
            subcontracted = gp.quicksum(
                subcontract[quarter, supplier, product]
                for supplier in suppliers
                if (supplier, product) in supplier_terms
            )
            shipped = gp.quicksum(ship[quarter, customer, product] for customer in customers)
            model.addConstr(
                inventory[quarter, product] == previous_inventory + made + subcontracted - shipped,
                name=f"inventory_balance[{quarter},{product}]",
            )

        model.addConstr(
            gp.quicksum(
                f(products[product], "warehouse_space_units") * inventory[quarter, product]
                for product in products
            )
            <= warehouse_capacity[quarter],
            name=f"warehouse_capacity[{quarter}]",
        )

        for customer in customers:
            for product in products:
                previous_backlog = 0.0 if q_idx == 0 else backlog[quarters[q_idx - 1], customer, product]
                dem = demand[(quarter, customer, product)]
                model.addConstr(
                    backlog[quarter, customer, product]
                    == previous_backlog + dem - ship[quarter, customer, product],
                    name=f"backlog_balance[{quarter},{customer},{product}]",
                )
                model.addConstr(
                    backlog[quarter, customer, product]
                    <= f(service_rules[(customer, product)], "max_quarterly_backlog_fraction") * dem,
                    name=f"quarterly_backlog[{quarter},{customer},{product}]",
                )

    for product, product_row in products.items():
        total_subcontract = gp.quicksum(
            subcontract[quarter, supplier, product]
            for quarter in quarters
            for supplier in suppliers
            if (supplier, product) in supplier_terms
        )
        total_ship = gp.quicksum(ship[quarter, customer, product] for quarter in quarters for customer in customers)
        model.addConstr(
            total_subcontract <= f(product_row, "max_horizon_subcontract_share") * total_ship,
            name=f"subcontract_share[{product}]",
        )
        model.addConstr(
            inventory[quarters[-1], product] >= f(product_row, "terminal_min_inventory"),
            name=f"terminal_inventory[{product}]",
        )

    for customer in customers:
        for product in products:
            total_ship = gp.quicksum(ship[quarter, customer, product] for quarter in quarters)
            total_demand = sum(demand[(quarter, customer, product)] for quarter in quarters)
            model.addConstr(
                total_ship >= f(service_rules[(customer, product)], "min_horizon_fill_rate") * total_demand,
                name=f"horizon_fill[{customer},{product}]",
            )
            model.addConstr(backlog[quarters[-1], customer, product] == 0.0)

    for row in data["cell_certification_capacity"]:
        quarter = row["quarter"]
        cell = row["cell_id"]
        products_in_cert = [item.strip() for item in row["product_ids"].split("|") if item.strip()]
        model.addConstr(
            gp.quicksum(regular_production[quarter, cell, product] + overtime_production[quarter, cell, product] for product in products_in_cert if (cell, product) in cell_products) <= f(row, "max_certified_units"),
            name=f"cert_capacity[{quarter},{cell},{row['certification_id']}]",
        )

    for row in data["customer_certification_rules"]:
        customer = row["customer_id"]
        product = row["product_id"]
        allowed_cells = {item.strip() for item in row["allowed_cells"].split("|") if item.strip()}
        allowed_suppliers = {item.strip() for item in row["allowed_suppliers"].split("|") if item.strip()}
        certified_supply = gp.quicksum(regular_production[q, cell, product] + overtime_production[q, cell, product] for q in quarters for cell in allowed_cells if (cell, product) in cell_products)
        certified_supply += gp.quicksum(subcontract[q, supplier, product] for q in quarters for supplier in allowed_suppliers if (supplier, product) in supplier_terms)
        shipped = gp.quicksum(ship[q, customer, product] for q in quarters)
        model.addConstr(certified_supply >= f(row, "min_certified_fraction") * shipped, name=f"customer_cert[{customer},{product}]")

    for row in data["fulfillment_windows"]:
        quarter = row["quarter"]
        customer = row["customer_id"]
        product = row["product_id"]
        model.addConstr(
            ship[quarter, customer, product]
            >= f(row, "min_ship_fraction_of_current_demand") * demand[(quarter, customer, product)],
            name=f"fulfillment_window[{quarter},{customer},{product}]",
        )

    variables = {
        "regular_production": regular_production,
        "overtime_production": overtime_production,
        "setup": setup,
        "procure_material": procure_material,
        "supplier_use": supplier_use,
        "subcontract": subcontract,
        "ship": ship,
        "backlog": backlog,
        "inventory": inventory,
    }
    return model, variables, data


def positive(value: float, tol: float = 1e-7) -> bool:
    return abs(value) > tol


def write_solution(path: Path, variables: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    quarters = data["quarters"]
    products = data["products"]
    customers = data["customers"]
    cells = data["cells"]
    cell_products = data["cell_products"]
    materials = data["materials"]
    suppliers = data["suppliers"]
    supplier_terms = data["supplier_terms"]

    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=[
                "variable",
                "quarter",
                "product",
                "cell",
                "supplier",
                "customer",
                "material",
                "quantity",
            ],
        )
        writer.writeheader()

        def emit(
            variable: str,
            quarter: str,
            value: float,
            product: str = "",
            cell: str = "",
            supplier: str = "",
            customer: str = "",
            material: str = "",
        ) -> None:
            if not positive(value):
                return
            writer.writerow(
                {
                    "variable": variable,
                    "quarter": quarter,
                    "product": product,
                    "cell": cell,
                    "supplier": supplier,
                    "customer": customer,
                    "material": material,
                    "quantity": f"{value:.10f}",
                }
            )

        for quarter in quarters:
            for cell, product in cell_products:
                emit(
                    "regular_production",
                    quarter,
                    variables["regular_production"][quarter, cell, product].X,
                    product=product,
                    cell=cell,
                )
                emit(
                    "overtime_production",
                    quarter,
                    variables["overtime_production"][quarter, cell, product].X,
                    product=product,
                    cell=cell,
                )
                emit("setup", quarter, variables["setup"][quarter, cell, product].X, product=product, cell=cell)
            for material in materials:
                emit("procure_material", quarter, variables["procure_material"][quarter, material].X, material=material)
            for supplier in suppliers:
                emit("supplier_use", quarter, variables["supplier_use"][quarter, supplier].X, supplier=supplier)
            for supplier, product in supplier_terms:
                emit(
                    "subcontract",
                    quarter,
                    variables["subcontract"][quarter, supplier, product].X,
                    product=product,
                    supplier=supplier,
                )
            for customer in customers:
                for product in products:
                    emit("ship", quarter, variables["ship"][quarter, customer, product].X, product=product, customer=customer)
                    emit(
                        "backlog",
                        quarter,
                        variables["backlog"][quarter, customer, product].X,
                        product=product,
                        customer=customer,
                    )
            for product in products:
                emit("inventory", quarter, variables["inventory"][quarter, product].X, product=product)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/IndustryOR_6_reference_solution.csv"), type=Path)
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
                "evaluation_total_cost": evaluation["total_cost"],
                "objective_components": evaluation["objective_components"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()


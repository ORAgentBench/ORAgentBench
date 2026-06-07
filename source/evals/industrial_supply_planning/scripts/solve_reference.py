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

from evaluate_solution import DEFAULT_ENV_DIR, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict[str, gp.tupledict], dict]:
    data = load_data(env_dir)
    months = data["months"]
    products = data["products"]
    materials = data["materials"]
    plants = data["plants"]
    dcs = data["dcs"]
    customers = data["customers"]
    plant_products = data["plant_products"]
    plant_product_rules = data["plant_product_rules"]
    bom = data["bom"]
    material_supply = data["material_supply"]
    material_contracts = data["material_contracts"]
    demand = data["demand"]
    inbound_routes = data["inbound_routes"]
    outbound_routes = data["outbound_routes"]
    availability = data["availability"]
    safety_stock = data["safety_stock"]
    inventory_caps = data["inventory_caps"]
    service_requirements = data["service_requirements"]
    co2_budget = data["co2_budget"]
    route_product_exceptions = data["route_product_exceptions"]
    customer_product_share_rules = data["customer_product_share_rules"]
    split_delivery_rules = data["split_delivery_rules"]
    transport_modes = data["transport_modes"]

    model = gp.Model("industrial_supply_planning_multicommodity")

    plant_month_index = [(month, plant) for month in months for plant in plants]
    production_index = [
        (month, plant, product)
        for month in months
        for plant, product in plant_products
    ]
    material_index = list(material_supply.keys())
    inbound_use_index = [(month, plant, dc) for month in months for plant, dc in inbound_routes]
    outbound_use_index = [(month, dc, customer) for month in months for dc, customer in outbound_routes]
    inbound_ship_index = [
        (month, plant, dc, product)
        for month in months
        for plant, dc in inbound_routes
        for product in products
    ]
    outbound_ship_index = [
        (month, dc, customer, product)
        for month in months
        for dc, customer in outbound_routes
        for product in products
    ]
    inventory_index = [(month, dc, product) for month in months for dc in dcs for product in products]
    shortage_index = list(demand.keys())

    regular_production = model.addVars(production_index, lb=0.0, name="regular_production")
    overtime_production = model.addVars(production_index, lb=0.0, name="overtime_production")
    product_setup = model.addVars(production_index, vtype=SCIP.BINARY, name="product_setup")
    procure_material = model.addVars(material_index, lb=0.0, name="procure_material")
    plant_open = model.addVars(plant_month_index, vtype=SCIP.BINARY, name="plant_open")
    startup = model.addVars(plant_month_index, vtype=SCIP.BINARY, name="startup")
    use_plant_dc = model.addVars(inbound_use_index, vtype=SCIP.BINARY, name="use_plant_dc")
    use_dc_customer = model.addVars(outbound_use_index, vtype=SCIP.BINARY, name="use_dc_customer")
    ship_plant_dc = model.addVars(inbound_ship_index, lb=0.0, name="ship_plant_dc")
    ship_dc_customer = model.addVars(outbound_ship_index, lb=0.0, name="ship_dc_customer")
    inventory = model.addVars(inventory_index, lb=0.0, name="inventory")
    shortage = model.addVars(shortage_index, lb=0.0, name="shortage")

    model.setObjective(
        gp.quicksum(
            float(plant_products[(plant, product)]["regular_conversion_cost_per_ton"])
            * regular_production[month, plant, product]
            for month, plant, product in production_index
        )
        + gp.quicksum(
            (
                float(plant_products[(plant, product)]["regular_conversion_cost_per_ton"])
                + float(plant_products[(plant, product)]["overtime_premium_cost_per_ton"])
            )
            * overtime_production[month, plant, product]
            for month, plant, product in production_index
        )
        + gp.quicksum(
            float(plant_product_rules[(plant, product)]["setup_cost_per_month"])
            * product_setup[month, plant, product]
            for month, plant, product in production_index
        )
        + gp.quicksum(
            float(material_supply[(month, plant, material)]["purchase_cost_per_ton"])
            * procure_material[month, plant, material]
            for month, plant, material in material_index
        )
        + gp.quicksum(
            float(plants[plant]["fixed_operating_cost"]) * plant_open[month, plant]
            + float(plants[plant]["startup_cost"]) * startup[month, plant]
            for month, plant in plant_month_index
        )
        + gp.quicksum(
            float(inbound_routes[(plant, dc)]["transport_cost_per_ton"])
            * ship_plant_dc[month, plant, dc, product]
            for month, plant, dc, product in inbound_ship_index
        )
        + gp.quicksum(
            float(inbound_routes[(plant, dc)]["fixed_cost_per_month"])
            * use_plant_dc[month, plant, dc]
            for month, plant, dc in inbound_use_index
        )
        + gp.quicksum(
            float(outbound_routes[(dc, customer)]["transport_cost_per_ton"])
            * ship_dc_customer[month, dc, customer, product]
            for month, dc, customer, product in outbound_ship_index
        )
        + gp.quicksum(
            float(outbound_routes[(dc, customer)]["fixed_cost_per_month"])
            * use_dc_customer[month, dc, customer]
            for month, dc, customer in outbound_use_index
        )
        + gp.quicksum(
            float(dcs[dc]["holding_cost_per_ton_month"])
            * float(products[product]["inventory_holding_multiplier"])
            * inventory[month, dc, product]
            for month, dc, product in inventory_index
        )
        + gp.quicksum(
            float(customers[customer]["shortage_penalty_per_ton"])
            * float(products[product]["shortage_penalty_multiplier"])
            * shortage[month, customer, product]
            for month, customer, product in shortage_index
        ),
        SCIP.MINIMIZE,
    )

    for month_idx, month in enumerate(months):
        for plant, pdata in plants.items():
            avail = availability[(month, plant)]
            regular_cap = float(pdata["regular_capacity_tons"]) * float(avail["regular_capacity_factor"])
            overtime_cap = float(pdata["overtime_capacity_tons"]) * float(avail["overtime_capacity_factor"])

            regular_usage = gp.quicksum(
                float(plant_products[(plant, product)]["regular_capacity_consumption_per_ton"])
                * regular_production[month, plant, product]
                for product in products
            )
            overtime_usage = gp.quicksum(
                float(plant_products[(plant, product)]["overtime_capacity_consumption_per_ton"])
                * overtime_production[month, plant, product]
                for product in products
            )
            total_output = gp.quicksum(
                regular_production[month, plant, product] + overtime_production[month, plant, product]
                for product in products
            )

            model.addConstr(
                regular_usage <= regular_cap * plant_open[month, plant],
                name=f"regular_capacity[{month},{plant}]",
            )
            model.addConstr(
                overtime_usage <= overtime_cap * plant_open[month, plant],
                name=f"overtime_capacity[{month},{plant}]",
            )
            model.addConstr(
                total_output >= float(pdata["min_run_tons"]) * plant_open[month, plant],
                name=f"minimum_run[{month},{plant}]",
            )

            previous_open = (
                float(pdata["initial_open"])
                if month_idx == 0
                else plant_open[months[month_idx - 1], plant]
            )
            model.addConstr(
                startup[month, plant] >= plant_open[month, plant] - previous_open,
                name=f"startup_lower[{month},{plant}]",
            )
            model.addConstr(
                startup[month, plant] <= plant_open[month, plant],
                name=f"startup_open_upper[{month},{plant}]",
            )
            model.addConstr(
                startup[month, plant] <= 1.0 - previous_open,
                name=f"startup_prev_upper[{month},{plant}]",
            )

            uptime = int(float(pdata.get("min_uptime_months", 1)))
            for offset in range(uptime):
                future_idx = month_idx + offset
                if future_idx >= len(months):
                    continue
                model.addConstr(
                    plant_open[months[future_idx], plant] >= startup[month, plant],
                    name=f"minimum_uptime[{month},{plant},{offset}]",
                )

            for product in products:
                product_output = (
                    regular_production[month, plant, product]
                    + overtime_production[month, plant, product]
                )
                rule = plant_product_rules[(plant, product)]
                model.addConstr(
                    product_setup[month, plant, product] <= plant_open[month, plant],
                    name=f"product_setup_open[{month},{plant},{product}]",
                )
                model.addConstr(
                    product_output
                    <= float(rule["max_monthly_output_tons"]) * product_setup[month, plant, product],
                    name=f"product_setup_upper[{month},{plant},{product}]",
                )
                model.addConstr(
                    product_output
                    >= float(rule["min_batch_tons_if_produced"]) * product_setup[month, plant, product],
                    name=f"product_setup_lower[{month},{plant},{product}]",
                )
                if months.index(month) < months.index(rule["qualified_from_month"]):
                    model.addConstr(
                        product_output == 0.0,
                        name=f"product_qualification[{month},{plant},{product}]",
                    )
                model.addConstr(
                    product_output
                    == gp.quicksum(
                        ship_plant_dc[month, plant, dc, product]
                        for p, dc in inbound_routes
                        if p == plant
                    ),
                    name=f"plant_product_balance[{month},{plant},{product}]",
                )

            for material in materials:
                consumed = gp.quicksum(
                    float(bom[(product, material)])
                    * (
                        regular_production[month, plant, product]
                        + overtime_production[month, plant, product]
                    )
                    for product in products
                )
                model.addConstr(
                    procure_material[month, plant, material] == consumed,
                    name=f"material_balance[{month},{plant},{material}]",
                )
                model.addConstr(
                    procure_material[month, plant, material]
                    <= float(material_supply[(month, plant, material)]["max_purchase_tons"]),
                    name=f"material_supply[{month},{plant},{material}]",
                )
                contract = material_contracts.get((month, plant, material))
                if contract is not None:
                    model.addConstr(
                        procure_material[month, plant, material]
                        >= float(contract["min_purchase_tons_if_open"]) * plant_open[month, plant],
                        name=f"material_contract[{month},{plant},{material}]",
                    )

        for plant, dc in inbound_routes:
            shipped = gp.quicksum(
                ship_plant_dc[month, plant, dc, product]
                for product in products
            )
            for product in products:
                exception = route_product_exceptions.get(("plant_dc", plant, dc, product))
                if exception is not None and int(exception["allowed"]) == 0:
                    model.addConstr(
                        ship_plant_dc[month, plant, dc, product] == 0.0,
                        name=f"inbound_route_product_exception[{month},{plant},{dc},{product}]",
                    )
            model.addConstr(
                shipped <= float(inbound_routes[(plant, dc)]["monthly_capacity_tons"])
                * use_plant_dc[month, plant, dc],
                name=f"inbound_activation_upper[{month},{plant},{dc}]",
            )
            model.addConstr(
                shipped >= float(inbound_routes[(plant, dc)]["min_shipment_tons_if_used"])
                * use_plant_dc[month, plant, dc],
                name=f"inbound_activation_lower[{month},{plant},{dc}]",
            )

        for dc, customer in outbound_routes:
            shipped = gp.quicksum(
                ship_dc_customer[month, dc, customer, product]
                for product in products
            )
            for product in products:
                exception = route_product_exceptions.get(("dc_customer", dc, customer, product))
                if exception is not None and int(exception["allowed"]) == 0:
                    model.addConstr(
                        ship_dc_customer[month, dc, customer, product] == 0.0,
                        name=f"outbound_route_product_exception[{month},{dc},{customer},{product}]",
                    )
            model.addConstr(
                shipped <= float(outbound_routes[(dc, customer)]["monthly_capacity_tons"])
                * use_dc_customer[month, dc, customer],
                name=f"outbound_activation_upper[{month},{dc},{customer}]",
            )
            model.addConstr(
                shipped >= float(outbound_routes[(dc, customer)]["min_shipment_tons_if_used"])
                * use_dc_customer[month, dc, customer],
                name=f"outbound_activation_lower[{month},{dc},{customer}]",
            )

        for dc, dcdata in dcs.items():
            inbound_total = gp.quicksum(
                ship_plant_dc[month, plant, w, product]
                for plant, w in inbound_routes
                if w == dc
                for product in products
            )
            outbound_total = gp.quicksum(
                ship_dc_customer[month, w, customer, product]
                for w, customer in outbound_routes
                if w == dc
                for product in products
            )
            inventory_total = gp.quicksum(
                inventory[month, dc, product]
                for product in products
            )

            model.addConstr(
                inventory_total <= float(dcdata["storage_capacity_tons"]),
                name=f"storage_capacity[{month},{dc}]",
            )
            model.addConstr(
                inbound_total <= float(dcdata["inbound_throughput_tons"]),
                name=f"inbound_throughput[{month},{dc}]",
            )
            model.addConstr(
                outbound_total <= float(dcdata["outbound_throughput_tons"]),
                name=f"outbound_throughput[{month},{dc}]",
            )

            for product in products:
                previous_inventory = inventory[months[month_idx - 1], dc, product] if month_idx > 0 else 0.0
                inbound = gp.quicksum(
                    ship_plant_dc[month, plant, w, product]
                    for plant, w in inbound_routes
                    if w == dc
                )
                outbound = gp.quicksum(
                    ship_dc_customer[month, w, customer, product]
                    for w, customer in outbound_routes
                    if w == dc
                )
                model.addConstr(
                    inventory[month, dc, product] == previous_inventory + inbound - outbound,
                    name=f"inventory_balance[{month},{dc},{product}]",
                )
                model.addConstr(
                    inventory[month, dc, product] >= safety_stock[(month, dc, product)],
                    name=f"safety_stock[{month},{dc},{product}]",
                )
                cap_rule = inventory_caps.get((month, dc, product))
                if cap_rule is not None:
                    model.addConstr(
                        inventory[month, dc, product] <= float(cap_rule["max_inventory_tons"]),
                        name=f"inventory_cap[{month},{dc},{product}]",
                    )

        for customer in customers:
            for product in products:
                shipped = gp.quicksum(
                    ship_dc_customer[month, dc, c, product]
                    for dc, c in outbound_routes
                    if c == customer
                )
                model.addConstr(
                    shipped + shortage[month, customer, product] == demand[(month, customer, product)],
                    name=f"demand_balance[{month},{customer},{product}]",
                )
                model.addConstr(
                    shortage[month, customer, product]
                    <= float(service_requirements[(customer, product)]["max_monthly_shortage_fraction"])
                    * demand[(month, customer, product)],
                    name=f"monthly_service[{month},{customer},{product}]",
                )

        monthly_emissions = gp.quicksum(
            (
                regular_production[month, plant, product]
                + overtime_production[month, plant, product]
            )
            * float(plant_products[(plant, product)]["process_co2_kg_per_ton"])
            for plant, product in plant_products
        )
        monthly_emissions += gp.quicksum(
            procure_material[month, plant, material]
            * float(material_supply[(month, plant, material)]["material_co2_kg_per_ton"])
            for plant in plants
            for material in materials
        )
        monthly_emissions += gp.quicksum(
            ship_plant_dc[month, plant, dc, product]
            * float(inbound_routes[(plant, dc)]["transport_co2_kg_per_ton"])
            for plant, dc in inbound_routes
            for product in products
        )
        monthly_emissions += gp.quicksum(
            ship_dc_customer[month, dc, customer, product]
            * float(outbound_routes[(dc, customer)]["transport_co2_kg_per_ton"])
            for dc, customer in outbound_routes
            for product in products
        )
        model.addConstr(monthly_emissions <= co2_budget[month], name=f"co2_budget[{month}]")

    for customer in customers:
        for product in products:
            total_demand = sum(demand[(month, customer, product)] for month in months)
            model.addConstr(
                gp.quicksum(shortage[month, customer, product] for month in months)
                <= (1.0 - float(service_requirements[(customer, product)]["min_horizon_fill_rate"]))
                * total_demand,
                name=f"horizon_fill_rate[{customer},{product}]",
            )

    for rule in customer_product_share_rules:
        customer = rule["customer_id"]
        product = rule["product_id"]
        preferred_dcs = set(rule["dc_ids"].split(";"))
        delivered = gp.quicksum(
            ship_dc_customer[month, dc, c, product]
            for month in months
            for dc, c in outbound_routes
            if c == customer
        )
        preferred = gp.quicksum(
            ship_dc_customer[month, dc, c, product]
            for month in months
            for dc, c in outbound_routes
            if c == customer and dc in preferred_dcs
        )
        model.addConstr(
            preferred >= float(rule["min_horizon_share"]) * delivered,
            name=f"customer_product_share[{customer},{product}]",
        )

    for rule in split_delivery_rules:
        month = rule["month"]
        customer = rule["customer_id"]
        product = rule["product_id"]
        dc = rule["dc_id"]
        model.addConstr(
            ship_dc_customer[month, dc, customer, product]
            >= float(rule["min_fraction_of_demand"]) * demand[(month, customer, product)],
            name=f"split_delivery[{month},{customer},{product},{dc}]",
        )

    for row in data["monthly_mode_capacity"]:
        mode_id = row["mode_id"]
        if mode_id == "RAIL":
            shipped = gp.quicksum(ship_plant_dc[row["month"], plant, dc, product] for plant, dc in inbound_routes for product in products if ("plant_dc", plant, dc, mode_id) in {(rt, src, dst, md) for rt, src, dst, md in [(k[0], k[1], k[2], k[3]) for k in transport_modes]})
        else:
            shipped = gp.quicksum(ship_dc_customer[row["month"], dc, customer, product] for dc, customer in outbound_routes for product in products if ("dc_customer", dc, customer, mode_id) in {(rt, src, dst, md) for rt, src, dst, md in [(k[0], k[1], k[2], k[3]) for k in transport_modes]})
        model.addConstr(shipped <= float(row["max_tons"]), name=f"mode_capacity[{row['month']},{mode_id}]")
        model.addConstr(shipped >= float(row["min_tons_if_used"]), name=f"mode_floor[{row['month']},{mode_id}]")

    for row in data["material_contract_tiers"]:
        key = (row["month"], row["plant_id"], row["material_id"])
        if key in material_supply:
            model.addConstr(procure_material[key] >= float(row["min_low_carbon_tons"]), name=f"material_tier[{row['month']},{row['plant_id']},{row['material_id']}]")

    variables = {
        "regular_production": regular_production,
        "overtime_production": overtime_production,
        "product_setup": product_setup,
        "procure_material": procure_material,
        "plant_open": plant_open,
        "startup": startup,
        "use_plant_dc": use_plant_dc,
        "use_dc_customer": use_dc_customer,
        "ship_plant_dc": ship_plant_dc,
        "ship_dc_customer": ship_dc_customer,
        "inventory": inventory,
        "shortage": shortage,
    }
    return model, variables, data


def value(var: gp.Var) -> float:
    return 0.0 if abs(var.X) <= 1e-7 else var.X


def route_mode(data: dict, route_type: str, src: str, dst: str) -> str:
    for rt, from_id, to_id, mode_id in data["transport_modes"]:
        if rt == route_type and from_id == src and to_id == dst:
            return mode_id
    return ""

def solution_rows(variables: dict[str, gp.tupledict], data: dict) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    def append(variable: str, month: str, item: str, src: str, dst: str, qty: float, mode_id: str = "") -> None:
        if qty > 1e-7:
            rows.append(
                {
                    "variable": variable,
                    "month": month,
                    "item": item,
                    "from": src,
                    "to": dst,
                    "mode_id": mode_id,
                    "quantity_tons": f"{qty:.9f}" if variable not in BINARY_VARIABLES else f"{qty:.0f}",
                }
            )

    for (month, plant, product), var in variables["regular_production"].items():
        append("regular_production", month, product, plant, "", value(var))
    for (month, plant, product), var in variables["overtime_production"].items():
        append("overtime_production", month, product, plant, "", value(var))
    for (month, plant, product), var in variables["product_setup"].items():
        append("product_setup", month, product, plant, "", value(var))
    for (month, plant, material), var in variables["procure_material"].items():
        append("procure_material", month, material, plant, "", value(var))
    for (month, plant), var in variables["plant_open"].items():
        append("plant_open", month, "", plant, "", value(var))
    for (month, plant), var in variables["startup"].items():
        append("startup", month, "", plant, "", value(var))
    for (month, plant, dc), var in variables["use_plant_dc"].items():
        append("use_plant_dc", month, "", plant, dc, value(var))
    for (month, dc, customer), var in variables["use_dc_customer"].items():
        append("use_dc_customer", month, "", dc, customer, value(var))
    for (month, plant, dc, product), var in variables["ship_plant_dc"].items():
        append("ship_plant_dc", month, product, plant, dc, value(var), route_mode(data, "plant_dc", plant, dc))
    for (month, dc, customer, product), var in variables["ship_dc_customer"].items():
        append("ship_dc_customer", month, product, dc, customer, value(var), route_mode(data, "dc_customer", dc, customer))
    for (month, dc, product), var in variables["inventory"].items():
        append("inventory", month, product, dc, "", value(var))
    for (month, customer, product), var in variables["shortage"].items():
        append("shortage", month, product, customer, "", value(var))

    order = {
        "regular_production": 0,
        "overtime_production": 1,
        "product_setup": 2,
        "procure_material": 3,
        "plant_open": 4,
        "startup": 5,
        "use_plant_dc": 6,
        "ship_plant_dc": 7,
        "use_dc_customer": 8,
        "ship_dc_customer": 9,
        "inventory": 10,
        "shortage": 11,
    }
    rows.sort(key=lambda r: (r["month"], order[r["variable"]], r["item"], r["from"], r["to"]))
    return rows


def write_solution(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["variable", "month", "item", "from", "to", "mode_id", "quantity_tons"])
        writer.writeheader()
        writer.writerows(rows)


BINARY_VARIABLES = {"plant_open", "startup", "product_setup", "use_plant_dc", "use_dc_customer"}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve the hidden industrial supply planning MILP with SCIP.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR, help="Public agent environment directory.")
    parser.add_argument("--write", type=Path, help="Optional path to write solution CSV.")
    parser.add_argument("--mip-gap", type=float, default=0.0005, help="SCIP relative MIP gap.")
    parser.add_argument("--quiet", action="store_true", help="Suppress SCIP output.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    model, variables, data = build_model(args.env_dir)
    model.Params.TimeLimit = 300
    model.Params.SCIPGap = args.mip_gap
    if args.quiet:
        model.Params.OutputFlag = 0
    model.optimize()

    if model.SolCount == 0:
        raise SystemExit(f"SCIP ended with status {model.status}")

    rows = solution_rows(variables, data)
    if args.write:
        write_solution(args.write, rows)

    total_shortage = sum(var.X for var in variables["shortage"].values())
    summary = {
        "objective": round(model.objVal, 6),
        "best_bound": round(model.ObjBound, 6),
        "positive_rows": sum(1 for row in rows if float(row["quantity_tons"]) > 1e-7),
        "solver": "pyscipopt",
        "status": "OPTIMAL" if model.status == SCIP.OPTIMAL else f"STATUS_{model.status}",
        "mip_gap": round(model.SCIPGap, 9),
        "mip_gap_target": args.mip_gap,
        "total_shortage_tons": round(total_shortage, 6),
        "variables": model.NumVars,
        "binary_variables": model.NumBinVars,
        "constraints": model.NumConstrs,
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

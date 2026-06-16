#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path


ENV_NAME = "industrial_supply_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)

    months = [
        row["month"]
        for row in sorted(read_csv(data_dir / "months.csv"), key=lambda r: int(r["period_index"]))
    ]
    products = {row["product_id"]: row for row in read_csv(data_dir / "products.csv")}
    materials = {row["material_id"]: row for row in read_csv(data_dir / "materials.csv")}
    plants = {row["plant_id"]: row for row in read_csv(data_dir / "plants.csv")}
    dcs = {row["dc_id"]: row for row in read_csv(data_dir / "distribution_centers.csv")}
    customers = {row["customer_id"]: row for row in read_csv(data_dir / "customers.csv")}
    plant_products = {
        (row["plant_id"], row["product_id"]): row
        for row in read_csv(data_dir / "plant_product_costs.csv")
    }
    plant_product_rules = {
        (row["plant_id"], row["product_id"]): row
        for row in read_csv(data_dir / "plant_product_rules.csv")
    }
    bom = {
        (row["product_id"], row["material_id"]): float(row["tons_material_per_ton_product"])
        for row in read_csv(data_dir / "material_bom.csv")
    }
    material_supply = {
        (row["month"], row["plant_id"], row["material_id"]): row
        for row in read_csv(data_dir / "material_supply.csv")
    }
    material_contracts = {
        (row["month"], row["plant_id"], row["material_id"]): row
        for row in read_csv(data_dir / "material_contracts.csv")
    }
    demand = {
        (row["month"], row["customer_id"], row["product_id"]): float(row["demand_tons"])
        for row in read_csv(data_dir / "demand.csv")
    }
    inbound_routes = {
        (row["plant_id"], row["dc_id"]): row
        for row in read_csv(data_dir / "plant_to_dc_routes.csv")
    }
    outbound_routes = {
        (row["dc_id"], row["customer_id"]): row
        for row in read_csv(data_dir / "dc_to_customer_routes.csv")
    }
    availability = {
        (row["month"], row["plant_id"]): row
        for row in read_csv(data_dir / "plant_month_availability.csv")
    }
    safety_stock = {
        (row["month"], row["dc_id"], row["product_id"]): float(row["min_inventory_tons"])
        for row in read_csv(data_dir / "safety_stock.csv")
    }
    inventory_caps = {
        (row["month"], row["dc_id"], row["product_id"]): row
        for row in read_csv(data_dir / "inventory_caps.csv")
    }
    service_requirements = {
        (row["customer_id"], row["product_id"]): row
        for row in read_csv(data_dir / "customer_service_requirements.csv")
    }
    co2_budget = {
        row["month"]: float(row["co2_budget_kg"])
        for row in read_csv(data_dir / "monthly_co2_budget.csv")
    }
    route_product_exceptions = {
        (row["route_type"], row["from_id"], row["to_id"], row["product_id"]): row
        for row in read_csv(data_dir / "route_product_exceptions.csv")
    }
    transport_modes = {
        (row["route_type"], row["from_id"], row["to_id"], row["mode_id"]): row
        for row in read_csv(data_dir / "transport_modes.csv")
    }
    customer_product_share_rules = read_csv(data_dir / "customer_product_share_rules.csv")
    split_delivery_rules = read_csv(data_dir / "split_delivery_rules.csv")

    return {
        "config": config,
        "months": months,
        "products": products,
        "materials": materials,
        "plants": plants,
        "dcs": dcs,
        "customers": customers,
        "plant_products": plant_products,
        "plant_product_rules": plant_product_rules,
        "bom": bom,
        "material_supply": material_supply,
        "material_contracts": material_contracts,
        "demand": demand,
        "inbound_routes": inbound_routes,
        "outbound_routes": outbound_routes,
        "availability": availability,
        "safety_stock": safety_stock,
        "inventory_caps": inventory_caps,
        "service_requirements": service_requirements,
        "co2_budget": co2_budget,
        "route_product_exceptions": route_product_exceptions,
        "transport_modes": transport_modes,
        "monthly_mode_capacity": read_csv(data_dir / "monthly_mode_capacity.csv"),
        "material_contract_tiers": read_csv(data_dir / "material_contract_tiers.csv"),
        "customer_product_share_rules": customer_product_share_rules,
        "split_delivery_rules": split_delivery_rules,
    }


def parse_solution(path: Path) -> dict:
    variable_names = {
        "regular_production",
        "overtime_production",
        "product_setup",
        "procure_material",
        "plant_open",
        "startup",
        "use_plant_dc",
        "use_dc_customer",
        "ship_plant_dc",
        "ship_dc_customer",
        "inventory",
        "shortage",
    }
    buckets = {name: defaultdict(float) for name in variable_names}
    mode_shipments = defaultdict(float)
    errors: list[str] = []

    with path.open(newline="") as f:
        reader = csv.DictReader(f)
        required = {"variable", "month", "item", "from", "to", "mode_id", "quantity_tons"}
        if set(reader.fieldnames or []) != required:
            errors.append(f"Solution columns must be exactly {sorted(required)}")
            return {"buckets": buckets, "mode_shipments": mode_shipments, "errors": errors}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            month = row["month"].strip()
            item = row["item"].strip()
            src = row["from"].strip()
            dst = row["to"].strip()
            mode_id = row["mode_id"].strip()
            try:
                qty = float(row["quantity_tons"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity_tons is not numeric")
                continue
            if not math.isfinite(qty):
                errors.append(f"Line {line_no}: quantity_tons must be finite")
                continue

            if qty < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {qty}")
                continue
            if abs(qty) <= 1e-9:
                continue
            if variable not in variable_names:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue

            if variable in {"regular_production", "overtime_production", "product_setup"}:
                buckets[variable][(month, src, item)] += qty
            elif variable == "procure_material":
                buckets[variable][(month, src, item)] += qty
            elif variable in {"plant_open", "startup"}:
                buckets[variable][(month, src)] += qty
            elif variable == "use_plant_dc":
                buckets[variable][(month, src, dst)] += qty
            elif variable == "use_dc_customer":
                buckets[variable][(month, src, dst)] += qty
            elif variable == "ship_plant_dc":
                buckets[variable][(month, src, dst, item)] += qty
                mode_shipments[(month, "plant_dc", src, dst, mode_id)] += qty
            elif variable == "ship_dc_customer":
                buckets[variable][(month, src, dst, item)] += qty
                mode_shipments[(month, "dc_customer", src, dst, mode_id)] += qty
            elif variable == "inventory":
                buckets[variable][(month, src, item)] += qty
            elif variable == "shortage":
                buckets[variable][(month, src, item)] += qty

    return {"buckets": buckets, "mode_shipments": mode_shipments, "errors": errors}


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def is_binary(value: float, tol: float) -> bool:
    return close(value, 0.0, tol) or close(value, 1.0, tol)


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    parsed = parse_solution(solution_path)
    buckets = parsed["buckets"]
    mode_shipments = parsed.get("mode_shipments", {})
    errors = parsed["errors"]
    tol = float(data["config"]["feasibility_tolerance"])
    binary_tol = float(data["config"].get("binary_tolerance", tol))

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
    transport_modes = data["transport_modes"]
    customer_product_share_rules = data["customer_product_share_rules"]
    split_delivery_rules = data["split_delivery_rules"]

    for (month, route_type, src, dst, mode_id), qty in mode_shipments.items():
        if qty <= tol:
            continue
        mode = transport_modes.get((route_type, src, dst, mode_id))
        if mode is None:
            errors.append(f"Unknown transport mode for {route_type} {src}->{dst}: {mode_id}")
        elif qty > float(mode["monthly_capacity_tons"]) + tol:
            errors.append(f"Transport mode lane capacity exceeded for {route_type} {src}->{dst} {mode_id} in {month}")

    for row in data["monthly_mode_capacity"]:
        shipped = sum(qty for (m, _rt, _src, _dst, mode_id), qty in mode_shipments.items() if m == row["month"] and mode_id == row["mode_id"])
        if shipped > float(row["max_tons"]) + tol:
            errors.append(f"Monthly mode capacity exceeded for {row['month']},{row['mode_id']}")
        if shipped > tol and shipped + tol < float(row["min_tons_if_used"]):
            errors.append(f"Monthly mode contract floor missed for {row['month']},{row['mode_id']}")

    for row in data["material_contract_tiers"]:
        procured = buckets["procure_material"].get((row["month"], row["plant_id"], row["material_id"]), 0.0)
        if procured + tol < float(row["min_low_carbon_tons"]):
            errors.append(f"Material contract tier missed for {row['month']},{row['plant_id']},{row['material_id']}")

    validate_solution_ids(
        buckets,
        errors,
        months,
        products,
        materials,
        plants,
        dcs,
        customers,
        plant_products,
        inbound_routes,
        outbound_routes,
    )

    monthly_emissions = defaultdict(float)
    costs = defaultdict(float)

    for month_idx, month in enumerate(months):
        for plant, pdata in plants.items():
            open_var = buckets["plant_open"].get((month, plant), 0.0)
            startup = buckets["startup"].get((month, plant), 0.0)
            if not is_binary(open_var, binary_tol):
                errors.append(f"plant_open must be binary for {plant}, {month}: {open_var}")
            if not is_binary(startup, binary_tol):
                errors.append(f"startup must be binary for {plant}, {month}: {startup}")

            previous_open = (
                float(pdata["initial_open"])
                if month_idx == 0
                else buckets["plant_open"].get((months[month_idx - 1], plant), 0.0)
            )
            if startup + tol < open_var - previous_open:
                errors.append(f"Startup logic violated for {plant}, {month}: startup {startup} < open - previous_open")
            if startup > open_var + tol:
                errors.append(f"Startup cannot exceed open for {plant}, {month}: {startup} > {open_var}")
            if startup > 1.0 - previous_open + tol:
                errors.append(f"Startup cannot occur when already open for {plant}, {month}")

            uptime = int(float(pdata.get("min_uptime_months", 1)))
            for offset in range(uptime):
                future_idx = month_idx + offset
                if future_idx >= len(months):
                    continue
                future_open = buckets["plant_open"].get((months[future_idx], plant), 0.0)
                if future_open + tol < startup:
                    errors.append(
                        f"Minimum uptime violated for {plant}: startup in {month} requires open in {months[future_idx]}"
                    )

            avail = availability[(month, plant)]
            regular_cap = float(pdata["regular_capacity_tons"]) * float(avail["regular_capacity_factor"])
            overtime_cap = float(pdata["overtime_capacity_tons"]) * float(avail["overtime_capacity_factor"])
            regular_usage = 0.0
            overtime_usage = 0.0
            total_output = 0.0

            for product in products:
                pp = plant_products[(plant, product)]
                rule = plant_product_rules[(plant, product)]
                regular = buckets["regular_production"].get((month, plant, product), 0.0)
                overtime = buckets["overtime_production"].get((month, plant, product), 0.0)
                setup = buckets["product_setup"].get((month, plant, product), 0.0)
                total_prod = regular + overtime
                regular_usage += regular * float(pp["regular_capacity_consumption_per_ton"])
                overtime_usage += overtime * float(pp["overtime_capacity_consumption_per_ton"])
                total_output += total_prod

                if not is_binary(setup, binary_tol):
                    errors.append(f"product_setup must be binary for {plant}, {product}, {month}: {setup}")
                if setup > open_var + tol:
                    errors.append(f"Product setup cannot exceed plant_open for {plant}, {product}, {month}: {setup} > {open_var}")
                qualified_month = rule["qualified_from_month"]
                if months.index(month) < months.index(qualified_month) and total_prod > tol:
                    errors.append(
                        f"Product not yet qualified for {plant}, {product}, {month}: qualified from {qualified_month}"
                    )
                max_output = float(rule["max_monthly_output_tons"])
                min_batch = float(rule["min_batch_tons_if_produced"])
                if total_prod > max_output * setup + tol:
                    errors.append(
                        f"Product setup/max output violated for {plant}, {product}, {month}: production {total_prod} > {max_output} * setup"
                    )
                if total_prod + tol < min_batch * setup:
                    errors.append(
                        f"Product minimum batch violated for {plant}, {product}, {month}: production {total_prod} < {min_batch} * setup"
                    )

                outbound = sum(
                    qty
                    for (m, p, _dc, pr), qty in buckets["ship_plant_dc"].items()
                    if m == month and p == plant and pr == product
                )
                if not close(total_prod, outbound, tol):
                    errors.append(
                        f"Plant product balance mismatch for {plant}, {product}, {month}: production {total_prod}, outbound {outbound}"
                    )

                monthly_emissions[month] += total_prod * float(pp["process_co2_kg_per_ton"])
                costs["product_setup"] += setup * float(rule["setup_cost_per_month"])
                costs["regular_conversion"] += regular * float(pp["regular_conversion_cost_per_ton"])
                costs["overtime_conversion"] += overtime * (
                    float(pp["regular_conversion_cost_per_ton"])
                    + float(pp["overtime_premium_cost_per_ton"])
                )

            if regular_usage > regular_cap * open_var + tol:
                errors.append(f"Regular capacity exceeded for {plant}, {month}: usage {regular_usage} > {regular_cap} * open")
            if overtime_usage > overtime_cap * open_var + tol:
                errors.append(f"Overtime capacity exceeded for {plant}, {month}: usage {overtime_usage} > {overtime_cap} * open")
            if total_output + tol < float(pdata["min_run_tons"]) * open_var:
                errors.append(f"Minimum run violated for {plant}, {month}: output {total_output} < min_run * open")

            costs["fixed_operating"] += open_var * float(pdata["fixed_operating_cost"])
            costs["startup"] += startup * float(pdata["startup_cost"])

            for material in materials:
                procured = buckets["procure_material"].get((month, plant, material), 0.0)
                consumed = sum(
                    bom[(product, material)]
                    * (
                        buckets["regular_production"].get((month, plant, product), 0.0)
                        + buckets["overtime_production"].get((month, plant, product), 0.0)
                    )
                    for product in products
                )
                if not close(procured, consumed, tol):
                    errors.append(
                        f"Material balance mismatch for {plant}, {material}, {month}: procured {procured}, consumed {consumed}"
                    )
                supply = material_supply[(month, plant, material)]
                if procured > float(supply["max_purchase_tons"]) + tol:
                    errors.append(
                        f"Material supply exceeded for {plant}, {material}, {month}: {procured} > {supply['max_purchase_tons']}"
                    )
                contract = material_contracts.get((month, plant, material))
                if contract is not None:
                    minimum = float(contract["min_purchase_tons_if_open"]) * open_var
                    if procured + tol < minimum:
                        errors.append(
                            f"Material take-or-pay minimum violated for {plant}, {material}, {month}: {procured} < {minimum}"
                        )
                costs["raw_material"] += procured * float(supply["purchase_cost_per_ton"])
                monthly_emissions[month] += procured * float(supply["material_co2_kg_per_ton"])

        for (plant, dc), route in inbound_routes.items():
            use = buckets["use_plant_dc"].get((month, plant, dc), 0.0)
            if not is_binary(use, binary_tol):
                errors.append(f"use_plant_dc must be binary for {plant}->{dc}, {month}: {use}")
            shipped = sum(
                buckets["ship_plant_dc"].get((month, plant, dc, product), 0.0)
                for product in products
            )
            for product in products:
                product_shipped = buckets["ship_plant_dc"].get((month, plant, dc, product), 0.0)
                exception = route_product_exceptions.get(("plant_dc", plant, dc, product))
                if exception is not None and int(exception["allowed"]) == 0 and product_shipped > tol:
                    errors.append(
                        f"Route-product exception violated for {plant}->{dc}, {product}, {month}: shipped {product_shipped}"
                    )
            cap = float(route["monthly_capacity_tons"])
            min_ship = float(route["min_shipment_tons_if_used"])
            if shipped > cap * use + tol:
                errors.append(f"Inbound lane capacity/activation violated for {plant}->{dc}, {month}: {shipped} > {cap} * use")
            if shipped + tol < min_ship * use:
                errors.append(f"Inbound lane minimum violated for {plant}->{dc}, {month}: {shipped} < {min_ship} * use")
            costs["plant_to_dc_transport"] += shipped * float(route["transport_cost_per_ton"])
            costs["plant_to_dc_fixed"] += use * float(route["fixed_cost_per_month"])
            monthly_emissions[month] += shipped * float(route["transport_co2_kg_per_ton"])

        for (dc, customer), route in outbound_routes.items():
            use = buckets["use_dc_customer"].get((month, dc, customer), 0.0)
            if not is_binary(use, binary_tol):
                errors.append(f"use_dc_customer must be binary for {dc}->{customer}, {month}: {use}")
            shipped = sum(
                buckets["ship_dc_customer"].get((month, dc, customer, product), 0.0)
                for product in products
            )
            for product in products:
                product_shipped = buckets["ship_dc_customer"].get((month, dc, customer, product), 0.0)
                exception = route_product_exceptions.get(("dc_customer", dc, customer, product))
                if exception is not None and int(exception["allowed"]) == 0 and product_shipped > tol:
                    errors.append(
                        f"Route-product exception violated for {dc}->{customer}, {product}, {month}: shipped {product_shipped}"
                    )
            cap = float(route["monthly_capacity_tons"])
            min_ship = float(route["min_shipment_tons_if_used"])
            if shipped > cap * use + tol:
                errors.append(f"Outbound lane capacity/activation violated for {dc}->{customer}, {month}: {shipped} > {cap} * use")
            if shipped + tol < min_ship * use:
                errors.append(f"Outbound lane minimum violated for {dc}->{customer}, {month}: {shipped} < {min_ship} * use")
            costs["dc_to_customer_transport"] += shipped * float(route["transport_cost_per_ton"])
            costs["dc_to_customer_fixed"] += use * float(route["fixed_cost_per_month"])
            monthly_emissions[month] += shipped * float(route["transport_co2_kg_per_ton"])

        for dc, dcdata in dcs.items():
            inbound_total = 0.0
            outbound_total = 0.0
            inventory_total = 0.0
            for product, product_data in products.items():
                inbound = sum(
                    qty
                    for (m, _plant, w, pr), qty in buckets["ship_plant_dc"].items()
                    if m == month and w == dc and pr == product
                )
                outbound = sum(
                    qty
                    for (m, w, _customer, pr), qty in buckets["ship_dc_customer"].items()
                    if m == month and w == dc and pr == product
                )
                previous_inventory = (
                    buckets["inventory"].get((months[month_idx - 1], dc, product), 0.0)
                    if month_idx > 0
                    else 0.0
                )
                inventory = buckets["inventory"].get((month, dc, product), 0.0)
                if not close(previous_inventory + inbound - outbound, inventory, tol):
                    errors.append(
                        f"DC balance mismatch for {dc}, {product}, {month}: prev_inv {previous_inventory} + inbound {inbound} - outbound {outbound} != inv {inventory}"
                    )
                if inventory + tol < safety_stock[(month, dc, product)]:
                    errors.append(f"Safety stock violated for {dc}, {product}, {month}: {inventory} < {safety_stock[(month, dc, product)]}")
                cap_rule = inventory_caps.get((month, dc, product))
                if cap_rule is not None:
                    cap = float(cap_rule["max_inventory_tons"])
                    if inventory > cap + tol:
                        errors.append(
                            f"Product inventory cap violated for {dc}, {product}, {month}: {inventory} > {cap}"
                        )
                inbound_total += inbound
                outbound_total += outbound
                inventory_total += inventory
                costs["inventory_holding"] += (
                    inventory
                    * float(dcdata["holding_cost_per_ton_month"])
                    * float(product_data["inventory_holding_multiplier"])
                )

            if inventory_total > float(dcdata["storage_capacity_tons"]) + tol:
                errors.append(f"Storage capacity exceeded for {dc}, {month}: {inventory_total} > {dcdata['storage_capacity_tons']}")
            if inbound_total > float(dcdata["inbound_throughput_tons"]) + tol:
                errors.append(f"Inbound throughput exceeded for {dc}, {month}: {inbound_total} > {dcdata['inbound_throughput_tons']}")
            if outbound_total > float(dcdata["outbound_throughput_tons"]) + tol:
                errors.append(f"Outbound throughput exceeded for {dc}, {month}: {outbound_total} > {dcdata['outbound_throughput_tons']}")

        for customer, cdata in customers.items():
            for product, product_data in products.items():
                shipped = sum(
                    qty
                    for (m, _dc, c, pr), qty in buckets["ship_dc_customer"].items()
                    if m == month and c == customer and pr == product
                )
                shortage = buckets["shortage"].get((month, customer, product), 0.0)
                required = demand[(month, customer, product)]
                if not close(shipped + shortage, required, tol):
                    errors.append(
                        f"Demand balance mismatch for {customer}, {product}, {month}: shipped {shipped} + shortage {shortage} != demand {required}"
                    )
                service = service_requirements[(customer, product)]
                max_shortage = float(service["max_monthly_shortage_fraction"]) * required
                if shortage > max_shortage + tol:
                    errors.append(
                        f"Monthly service limit violated for {customer}, {product}, {month}: shortage {shortage} > {max_shortage}"
                    )
                costs["shortage"] += (
                    shortage
                    * float(cdata["shortage_penalty_per_ton"])
                    * float(product_data["shortage_penalty_multiplier"])
                )

        if monthly_emissions[month] > co2_budget[month] + tol:
            errors.append(f"CO2 budget exceeded for {month}: {monthly_emissions[month]} > {co2_budget[month]}")

    for customer in customers:
        for product in products:
            total_demand = sum(demand[(month, customer, product)] for month in months)
            total_shortage = sum(
                buckets["shortage"].get((month, customer, product), 0.0)
                for month in months
            )
            max_horizon_shortage = (
                1.0 - float(service_requirements[(customer, product)]["min_horizon_fill_rate"])
            ) * total_demand
            if total_shortage > max_horizon_shortage + tol:
                errors.append(
                    f"Horizon fill-rate violated for {customer}, {product}: shortage {total_shortage} > {max_horizon_shortage}"
                )

    for rule in customer_product_share_rules:
        customer = rule["customer_id"]
        product = rule["product_id"]
        allowed_dcs = set(rule["dc_ids"].split(";"))
        min_share = float(rule["min_horizon_share"])
        preferred_ship = sum(
            qty
            for (month, dc, c, pr), qty in buckets["ship_dc_customer"].items()
            if c == customer and pr == product and dc in allowed_dcs
        )
        delivered = sum(
            qty
            for (month, dc, c, pr), qty in buckets["ship_dc_customer"].items()
            if c == customer and pr == product
        )
        if preferred_ship + tol < min_share * delivered:
            errors.append(
                f"Customer-product share rule violated for {customer}, {product}: {preferred_ship} < {min_share} * delivered {delivered}"
            )

    for rule in split_delivery_rules:
        month = rule["month"]
        customer = rule["customer_id"]
        product = rule["product_id"]
        dc = rule["dc_id"]
        min_fraction = float(rule["min_fraction_of_demand"])
        shipped = buckets["ship_dc_customer"].get((month, dc, customer, product), 0.0)
        required = min_fraction * demand[(month, customer, product)]
        if shipped + tol < required:
            errors.append(
                f"Split delivery rule violated for {customer}, {product}, {month}, {dc}: {shipped} < {required}"
            )

    total_shortage = sum(buckets["shortage"].values())
    ending_inventory = sum(
        buckets["inventory"].get((months[-1], dc, product), 0.0)
        for dc in dcs
        for product in products
    )
    total_cost = None if errors else sum(costs.values())

    return {
        "feasible": not errors,
        "errors": errors,
        "total_cost": None if total_cost is None else round(total_cost, 6),
        "cost_breakdown": {k: round(v, 6) for k, v in sorted(costs.items())},
        "total_shortage_tons": round(total_shortage, 6),
        "ending_inventory_tons": round(ending_inventory, 6),
        "monthly_co2_kg": {month: round(monthly_emissions[month], 6) for month in months},
    }


def validate_solution_ids(
    buckets: dict,
    errors: list[str],
    months: list[str],
    products: dict,
    materials: dict,
    plants: dict,
    dcs: dict,
    customers: dict,
    plant_products: dict,
    inbound_routes: dict,
    outbound_routes: dict,
) -> None:
    for variable in ("regular_production", "overtime_production", "product_setup"):
        for month, plant, product in buckets[variable]:
            if month not in months:
                errors.append(f"Unknown month in {variable}: {month}")
            if (plant, product) not in plant_products:
                errors.append(f"Unknown plant-product in {variable}: {plant}, {product}")

    for month, plant, material in buckets["procure_material"]:
        if month not in months:
            errors.append(f"Unknown month in procure_material: {month}")
        if plant not in plants:
            errors.append(f"Unknown plant in procure_material: {plant}")
        if material not in materials:
            errors.append(f"Unknown material in procure_material: {material}")

    for variable in ("plant_open", "startup"):
        for month, plant in buckets[variable]:
            if month not in months:
                errors.append(f"Unknown month in {variable}: {month}")
            if plant not in plants:
                errors.append(f"Unknown plant in {variable}: {plant}")

    for month, plant, dc in buckets["use_plant_dc"]:
        if month not in months:
            errors.append(f"Unknown month in use_plant_dc: {month}")
        if (plant, dc) not in inbound_routes:
            errors.append(f"Unknown inbound route in use_plant_dc: {plant}->{dc}")

    for month, dc, customer in buckets["use_dc_customer"]:
        if month not in months:
            errors.append(f"Unknown month in use_dc_customer: {month}")
        if (dc, customer) not in outbound_routes:
            errors.append(f"Unknown outbound route in use_dc_customer: {dc}->{customer}")

    for month, plant, dc, product in buckets["ship_plant_dc"]:
        if month not in months:
            errors.append(f"Unknown month in ship_plant_dc: {month}")
        if product not in products:
            errors.append(f"Unknown product in ship_plant_dc: {product}")
        if (plant, dc) not in inbound_routes:
            errors.append(f"Unknown inbound route: {plant}->{dc}")

    for month, dc, customer, product in buckets["ship_dc_customer"]:
        if month not in months:
            errors.append(f"Unknown month in ship_dc_customer: {month}")
        if product not in products:
            errors.append(f"Unknown product in ship_dc_customer: {product}")
        if (dc, customer) not in outbound_routes:
            errors.append(f"Unknown outbound route: {dc}->{customer}")

    for month, dc, product in buckets["inventory"]:
        if month not in months:
            errors.append(f"Unknown month in inventory: {month}")
        if dc not in dcs:
            errors.append(f"Unknown distribution center in inventory: {dc}")
        if product not in products:
            errors.append(f"Unknown product in inventory: {product}")

    for month, customer, product in buckets["shortage"]:
        if month not in months:
            errors.append(f"Unknown month in shortage: {month}")
        if customer not in customers:
            errors.append(f"Unknown customer in shortage: {customer}")
        if product not in products:
            errors.append(f"Unknown product in shortage: {product}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate an industrial supply planning solution.")
    parser.add_argument("--solution", type=Path, required=True, help="Path to solution CSV.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR, help="Public agent environment directory.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

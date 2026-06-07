#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    ALL_VARIABLES,
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    STAGE_START,
    bucket_value,
    f,
    initial_inventory,
    frozen_policy_rows,
    load_data,
    next_regional_demand,
    parse_solution,
    previous_plan,
    state_inventory,
    validate_and_score,
)


def build_and_solve(env_dir: Path, stage: str, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    start_week = STAGE_START[stage]
    weeks = sorted(int(row["week"]) for row in data["weeks"] if int(row["week"]) >= start_week)
    products = list(data["products_by_id"])
    plants = list(data["plants_by_id"])
    dcs = list(data["warehouses_by_id"])
    customers = list(data["customers_by_id"])
    materials = list(data["materials_by_id"])
    policy = data["policy_by_stage"][stage]
    reserve_multiplier = f(policy, "reserve_multiplier_next_week_demand")
    material_discount = f(policy, "material_robust_discount", 1.0)
    replan_penalty = f(policy, "replan_change_penalty_per_ton")
    start_inv = initial_inventory(data) if stage == "initial" else state_inventory(env_dir, stage)
    prev = previous_plan(env_dir, stage)

    model = Model(f"dynamic_cold_chain_vaccine_replanning_{stage}")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    setup = {}
    reg = {}
    ot = {}
    for w in weeks:
        for plant in plants:
            for product in products:
                if (plant, product) not in data["plant_products_by_key"]:
                    continue
                setup[(w, plant, product)] = model.addVar(vtype="B", name=f"setup_{w}_{plant}_{product}")
                reg[(w, plant, product)] = model.addVar(lb=0.0, name=f"reg_{w}_{plant}_{product}")
                ot[(w, plant, product)] = model.addVar(lb=0.0, name=f"ot_{w}_{plant}_{product}")

    ship_pd = {
        (w, plant, dc, product): model.addVar(lb=0.0, name=f"pd_{w}_{plant}_{dc}_{product}")
        for w in weeks
        for plant in plants
        for dc in dcs
        for product in products
        if (plant, dc) in data["plant_to_dc_by_key"] and (plant, product) in data["plant_products_by_key"]
    }
    ship_dc = {
        (w, dc, customer, product): model.addVar(lb=0.0, name=f"dc_{w}_{dc}_{customer}_{product}")
        for w in weeks
        for dc in dcs
        for customer in customers
        for product in products
        if (dc, customer) in data["dc_to_customer_by_key"]
    }
    transfer = {
        (w, src, dst, product): model.addVar(lb=0.0, name=f"tr_{w}_{src}_{dst}_{product}")
        for w in weeks
        for src in dcs
        for dst in dcs
        for product in products
        if src != dst and (src, dst) in data["dc_transfer_by_key"]
    }
    inv = {
        (w, dc, product): model.addVar(lb=0.0, name=f"inv_{w}_{dc}_{product}")
        for w in weeks
        for dc in dcs
        for product in products
    }
    shortage = {
        (w, customer, product): model.addVar(lb=0.0, name=f"short_{w}_{customer}_{product}")
        for w in weeks
        for customer in customers
        for product in products
    }
    emerg = {
        (w, plant, material): model.addVar(lb=0.0, name=f"emerg_{w}_{plant}_{material}")
        for w in weeks
        for plant in plants
        for material in materials
    }
    validated_shipper = {}
    if stage == "week6":
        for row in data.get("validated_shipper_policy", []):
            if row.get("stage") != stage:
                continue
            for w in weeks:
                if int(row["start_week"]) <= w <= int(row["end_week"]):
                    key = (w, row["dc_id"], row["customer_id"], row["product_id"])
                    validated_shipper[key] = model.addVar(vtype="I", lb=0.0, ub=f(row, "weekly_box_limit"), name=f"shipper_{w}_{row['dc_id']}_{row['customer_id']}_{row['product_id']}")

    objective_terms = []

    for w in weeks:
        for plant in plants:
            plant_row = data["plants_by_id"][plant]
            regular_hours = []
            overtime_hours = []
            setup_hours = []
            for product in products:
                if (w, plant, product) not in setup:
                    continue
                cap = data["plant_products_by_key"][(plant, product)]
                total_prod = reg[(w, plant, product)] + ot[(w, plant, product)]
                model.addCons(total_prod <= f(cap, "max_weekly_tons") * setup[(w, plant, product)])
                model.addCons(total_prod >= f(cap, "min_run_tons") * setup[(w, plant, product)])
                regular_hours.append(reg[(w, plant, product)] / f(cap, "tons_per_hour"))
                overtime_hours.append(ot[(w, plant, product)] / f(cap, "tons_per_hour"))
                setup_hours.append(f(cap, "setup_hours") * setup[(w, plant, product)])
                outbound = quicksum(
                    ship_pd[(w, plant, dc, product)]
                    for dc in dcs
                    if (w, plant, dc, product) in ship_pd
                )
                model.addCons(outbound <= total_prod)
                objective_terms.extend(
                    [
                        f(cap, "regular_cost_per_ton") * reg[(w, plant, product)],
                        f(cap, "overtime_cost_per_ton") * ot[(w, plant, product)],
                        f(cap, "setup_cost") * setup[(w, plant, product)],
                    ]
                )
            model.addCons(quicksum(regular_hours) <= f(plant_row, "regular_hours"))
            model.addCons(quicksum(overtime_hours) <= f(plant_row, "overtime_hours"))
            model.addCons(quicksum(setup_hours) <= f(plant_row, "weekly_setup_team_hours"))

        for plant in plants:
            for material in materials:
                use_terms = []
                for product in products:
                    coef = data["bom_by_product"].get(product, {}).get(material, 0.0)
                    if coef and (w, plant, product) in reg:
                        use_terms.append(coef * (reg[(w, plant, product)] + ot[(w, plant, product)]))
                supply = data["material_supply_by_key"][(w, plant, material)]
                pipeline_material = data["pipeline_material_by_key"].get((w, plant, material), 0.0)
                model.addCons(
                    quicksum(use_terms)
                    <= f(supply, "regular_available_tons") * material_discount + pipeline_material + emerg[(w, plant, material)]
                )
                model.addCons(emerg[(w, plant, material)] <= f(supply, "emergency_cap_tons"))
                objective_terms.append(f(data["materials_by_id"][material], "emergency_unit_cost") * emerg[(w, plant, material)])

        for plant in plants:
            for dc in dcs:
                if (plant, dc) not in data["plant_to_dc_by_key"]:
                    continue
                lane = data["plant_to_dc_by_key"][(plant, dc)]
                expr = quicksum(ship_pd[(w, plant, dc, product)] for product in products if (w, plant, dc, product) in ship_pd)
                model.addCons(expr <= f(lane, "weekly_capacity_tons"))
                for product in products:
                    if (w, plant, dc, product) in ship_pd:
                        objective_terms.append(f(lane, "cost_per_ton") * ship_pd[(w, plant, dc, product)])

        for src in dcs:
            for dst in dcs:
                if (src, dst) not in data["dc_transfer_by_key"]:
                    continue
                lane = data["dc_transfer_by_key"][(src, dst)]
                expr = quicksum(transfer[(w, src, dst, product)] for product in products if (w, src, dst, product) in transfer)
                model.addCons(expr <= f(lane, "weekly_capacity_tons"))
                for product in products:
                    if (w, src, dst, product) in transfer:
                        objective_terms.append(f(lane, "cost_per_ton") * transfer[(w, src, dst, product)])

        for dc in dcs:
            for customer in customers:
                if (dc, customer) not in data["dc_to_customer_by_key"]:
                    continue
                lane = data["dc_to_customer_by_key"][(dc, customer)]
                expr = quicksum(ship_dc[(w, dc, customer, product)] for product in products if (w, dc, customer, product) in ship_dc)
                model.addCons(expr <= f(lane, "weekly_capacity_tons"))
                for product in products:
                    if (w, dc, customer, product) in ship_dc:
                        objective_terms.append((f(lane, "cost_per_ton") + f(data["warehouses_by_id"][dc], "handling_cost_per_ton")) * ship_dc[(w, dc, customer, product)])

        for customer in customers:
            for product in products:
                demand = data["demand_by_key"].get((w, customer, product), 0.0)
                served = quicksum(
                    ship_dc[(w, dc, customer, product)]
                    for dc in dcs
                    if (w, dc, customer, product) in ship_dc
                )
                model.addCons(served + shortage[(w, customer, product)] == demand)
                model.addCons(shortage[(w, customer, product)] <= (1.0 - f(data["customers_by_id"][customer], "min_service_rate")) * demand)
                segment = data["customers_by_id"][customer].get("segment", "")
                penalty_key = "strategic_shortage_penalty_per_ton" if segment in {"hospital", "public_health"} else "shortage_penalty_per_ton"
                objective_terms.append(f(data["products_by_id"][product], penalty_key) * shortage[(w, customer, product)])

        for dc in dcs:
            total_inv = []
            for product in products:
                prev_inv = start_inv.get((dc, product), 0.0) if w == start_week else inv[(w - 1, dc, product)]
                pipeline_product = data["pipeline_product_by_key"].get((w, dc, product), 0.0)
                inbound = quicksum(
                    ship_pd[(w, plant, dc, product)]
                    for plant in plants
                    if (w, plant, dc, product) in ship_pd
                )
                outbound = quicksum(
                    ship_dc[(w, dc, customer, product)]
                    for customer in customers
                    if (w, dc, customer, product) in ship_dc
                )
                tr_in = quicksum(
                    transfer[(w, src, dc, product)]
                    for src in dcs
                    if (w, src, dc, product) in transfer
                )
                tr_out = quicksum(
                    transfer[(w, dc, dst, product)]
                    for dst in dcs
                    if (w, dc, dst, product) in transfer
                )
                model.addCons(inv[(w, dc, product)] == prev_inv + pipeline_product + inbound + tr_in - outbound - tr_out)
                reserve = reserve_multiplier * next_regional_demand(data, dc, product, w)
                model.addCons(inv[(w, dc, product)] >= data["safety_by_key"].get((dc, product), 0.0) + reserve)
                total_inv.append(inv[(w, dc, product)])
                objective_terms.append(f(data["products_by_id"][product], "hold_cost_per_ton_week") * inv[(w, dc, product)])
            model.addCons(quicksum(total_inv) <= f(data["warehouses_by_id"][dc], "capacity_tons"))

        if stage == "week6":
            for pol in data.get("validated_shipper_policy", []):
                if pol.get("stage") != stage or not (int(pol["start_week"]) <= w <= int(pol["end_week"])):
                    continue
                key = (w, pol["dc_id"], pol["customer_id"], pol["product_id"])
                if key in validated_shipper and key in ship_dc:
                    model.addCons(ship_dc[key] <= f(pol, "box_capacity_tons") * validated_shipper[key])
                    objective_terms.append(f(pol, "cost_per_box") * validated_shipper[key])

    if prev is not None and replan_penalty > 0:
        var_maps = {
            "produce_regular": reg,
            "produce_overtime": ot,
            "ship_plant_dc": ship_pd,
            "ship_dc_customer": ship_dc,
            "transfer_dc": transfer,
        }
        for policy in frozen_policy_rows(data, stage):
            variable = policy["variable"]
            if variable not in var_maps:
                continue
            start = int(policy["start_week"])
            end = int(policy["end_week"])
            min_fraction = f(policy, "minimum_fraction")
            max_fraction = f(policy, "maximum_fraction")
            customer_filter = policy.get("customer_filter", "all")
            for key, prior in prev[variable].items():
                week = int(key[0])
                if week < start or week > end or key not in var_maps[variable]:
                    continue
                if variable == "ship_dc_customer":
                    customer_id = key[2]
                    segment = data["customers_by_id"].get(customer_id, {}).get("segment", "")
                    if customer_filter == "strategic" and segment not in {"hospital", "public_health"}:
                        continue
                    if customer_filter in {"non_strategic", "non_priority"} and segment in {"hospital", "public_health"}:
                        continue
                    if customer_filter == "priority_health" and segment not in {"hospital", "public_health", "rural"}:
                        continue
                    if customer_filter not in {"", "all", "strategic", "non_strategic", "non_priority", "priority_health"} and segment != customer_filter:
                        continue
                variable_ref = var_maps[variable][key]
                model.addCons(variable_ref >= min_fraction * prior)
                model.addCons(variable_ref <= max_fraction * prior)
        for var_name, var_map in var_maps.items():
            for key, variable in var_map.items():
                if int(key[0]) not in weeks:
                    continue
                prior = bucket_value(prev, var_name, key)
                pos = model.addVar(lb=0.0, name=f"devp_{var_name}_{'_'.join(map(str, key))}")
                neg = model.addVar(lb=0.0, name=f"devn_{var_name}_{'_'.join(map(str, key))}")
                model.addCons(variable - prior == pos - neg)
                objective_terms.append(replan_penalty * (pos + neg))

    model.setObjective(quicksum(objective_terms), "minimize")
    model.optimize()
    return model, {
        "setup": setup,
        "produce_regular": reg,
        "produce_overtime": ot,
        "ship_plant_dc": ship_pd,
        "ship_dc_customer": ship_dc,
        "transfer_dc": transfer,
        "inventory": inv,
        "shortage": shortage,
        "emergency_material": emerg,
        "validated_shipper": validated_shipper,
    }


def value(model: Model, var) -> float:
    try:
        return float(model.getVal(var))
    except Exception:
        return 0.0


def write_solution(model: Model, vars_by_name: dict, output: Path) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = []
    for (w, plant, product), var in vars_by_name["setup"].items():
        if value(model, var) > 0.5:
            rows.append(["setup", w, product, plant, "", 1])
    for name in ("produce_regular", "produce_overtime"):
        for (w, plant, product), var in vars_by_name[name].items():
            qty = value(model, var)
            if qty > 1e-6:
                rows.append([name, w, product, plant, "", round(qty, 8)])
    for (w, plant, dc, product), var in vars_by_name["ship_plant_dc"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["ship_plant_dc", w, product, plant, dc, round(qty, 8)])
    for (w, dc, customer, product), var in vars_by_name["ship_dc_customer"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["ship_dc_customer", w, product, dc, customer, round(qty, 8)])
    for (w, src, dst, product), var in vars_by_name["transfer_dc"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["transfer_dc", w, product, src, dst, round(qty, 8)])
    for (w, dc, product), var in vars_by_name["inventory"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["inventory", w, product, dc, "", round(qty, 8)])
    for (w, customer, product), var in vars_by_name["shortage"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["shortage", w, product, customer, "", round(qty, 8)])
    for (w, plant, material), var in vars_by_name["emergency_material"].items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["emergency_material", w, material, "external", plant, round(qty, 8)])
    for (w, dc, customer, product), var in vars_by_name.get("validated_shipper", {}).items():
        qty = value(model, var)
        if qty > 1e-6:
            rows.append(["validated_shipper", w, product, dc, customer, round(qty, 8)])
    rows.sort(key=lambda r: (int(r[1]), r[0], r[3], r[4], r[2]))
    with output.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(REQUIRED_COLUMNS)
        writer.writerows(rows)


def default_output(stage: str, env_dir: Path) -> Path:
    name = {"initial": "initial_plan.csv", "week2": "step2_replan.csv", "week4": "step3_replan.csv", "week6": "step4_replan.csv"}[stage]
    return env_dir / "submissions" / name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_START), default="initial")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, vars_by_name = build_and_solve(args.env_dir, args.stage, args.time_limit, args.mip_gap, args.quiet)
    output = args.output or default_output(args.stage, args.env_dir)
    write_solution(model, vars_by_name, output)
    result = validate_and_score(output, args.env_dir, args.stage, write_state=True)
    log_name = {"initial": "solve_log_initial.md", "week2": "solve_log_step2.md", "week4": "solve_log_step3.md", "week6": "solve_log_step4.md"}[args.stage]
    log_path = args.env_dir / "submissions" / log_name
    log_path.write_text(
        "\n".join(
            [
                f"# Reference solve log: {args.stage}",
                "",
                f"SCIP status: {model.getStatus()}",
                f"Objective: {result.get('objective')}",
                f"Feasible by evaluator: {result.get('feasible')}",
                f"Errors: {result.get('errors', [])[:5]}",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    model_name = {"initial": "model_initial.md", "week2": "model_step2.md", "week4": "model_step3.md", "week6": "model_step4.md"}[args.stage]
    (args.env_dir / "submissions" / model_name).write_text(
        "Reference model: mixed-integer rolling production, inventory, shipment, service, and replanning-cost model.\n",
        encoding="utf-8",
    )
    return 0 if result.get("feasible") else 1


if __name__ == "__main__":
    raise SystemExit(main())

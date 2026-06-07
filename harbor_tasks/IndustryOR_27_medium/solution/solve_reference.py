#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    STAGES,
    compute_components,
    evaluate,
    f,
    load_data,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    model = Model("IndustryOR_27_medium_meridian_two_stage_factory")

    production_index = [
        (month, stage, machine, product)
        for month in data["months"]
        for stage, machine, product in data["routes"]
    ]
    shipment_index = list(data["demand"].keys())
    setup_index = [(month, product) for month in data["months"] for product in data["products"]]
    overtime_index = [(month, machine) for month in data["months"] for machine in data["machines"]]
    inventory_index = [(month, product) for month in data["months"] for product in data["products"]]
    transition_index = [(month, product) for month in data["months"] for product in data["products"]]

    production = {
        key: model.addVar(lb=0.0, name=f"production[{','.join(key)}]")
        for key in production_index
    }
    shipment = {
        key: model.addVar(lb=0.0, ub=f(data["demand"][key], "max_demand_units"), name=f"shipment[{','.join(key)}]")
        for key in shipment_index
    }
    setup = {
        key: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"setup[{key[0]},{key[1]}]")
        for key in setup_index
    }
    overtime = {
        key: model.addVar(lb=0.0, ub=f(data["capacity"][key], "overtime_hours"), name=f"overtime[{key[0]},{key[1]}]")
        for key in overtime_index
    }
    inventory = {
        key: model.addVar(
            lb=0.0,
            ub=f(data["inventory_policy"][key[1]], "max_ending_inventory"),
            name=f"inventory[{key[0]},{key[1]}]",
        )
        for key in inventory_index
    }
    start = {
        key: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"start[{key[0]},{key[1]}]")
        for key in transition_index
    }
    continuation = {
        key: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"continuation[{key[0]},{key[1]}]")
        for key in transition_index
    }

    revenue = quicksum(
        f(data["products"][product], "unit_price")
        * f(data["channels"][channel], "price_multiplier")
        * shipment[month, product, channel]
        for month, product, channel in shipment_index
    )
    raw_cost = quicksum(
        f(data["products"][product], "raw_material_cost")
        * quicksum(
            production[month, "B", machine, product]
            for stage, machine, route_product in data["routes"]
            if stage == "B" and route_product == product
        )
        for month in data["months"]
        for product in data["products"]
    )
    processing_cost = quicksum(
        f(data["machines"][machine], "regular_cost_per_hour")
        * f(data["routes"][(stage, machine, product)], "hours_per_unit")
        * production[month, stage, machine, product]
        for month, stage, machine, product in production_index
    ) + quicksum(
        f(data["machines"][machine], "regular_cost_per_hour")
        * f(data["setup_hours"][(stage, machine, product)], "setup_hours")
        * setup[month, product]
        for month in data["months"]
        for stage, machine, product in data["setup_hours"]
    )
    overtime_cost = quicksum(
        f(data["machines"][machine], "overtime_premium_per_hour") * overtime[month, machine]
        for month, machine in overtime_index
    )
    setup_cost = quicksum(
        f(data["setup_rules"][product], "setup_cost") * setup[month, product]
        for month, product in setup_index
    )
    holding_cost = quicksum(
        f(data["inventory_policy"][product], "holding_cost_per_unit_month") * inventory[month, product]
        for month, product in inventory_index
    )
    restart_cost = quicksum(
        f(data["campaign_transition"][product], "restart_penalty_cost") * start[month, product]
        for month, product in transition_index
    )
    model.setObjective(
        revenue - raw_cost - processing_cost - overtime_cost - setup_cost - holding_cost - restart_cost,
        "maximize",
    )

    for month in data["months"]:
        for product in data["products"]:
            shipped = quicksum(shipment[month, product, channel] for channel in data["channels"])
            made = quicksum(
                production[month, "B", machine, product]
                for stage, machine, route_product in data["routes"]
                if stage == "B" and route_product == product
            )
            for stage in STAGES:
                produced = quicksum(
                    production[month, route_stage, machine, route_product]
                    for route_stage, machine, route_product in data["routes"]
                    if route_stage == stage and route_product == product
                )
                model.addCons(produced == made, name=f"stage_balance[{month},{stage},{product}]")
            rule = data["setup_rules"][product]
            model.addCons(made <= f(rule, "max_campaign_units") * setup[month, product], name=f"setup_upper[{month},{product}]")
            model.addCons(made >= f(rule, "min_campaign_units") * setup[month, product], name=f"setup_lower[{month},{product}]")

            previous = (
                f(data["inventory_policy"][product], "initial_inventory")
                if data["month_pos"][month] == 0
                else inventory[data["months"][data["month_pos"][month] - 1], product]
            )
            lag = int(float(data["quality_release"][product]["release_lag_months"]))
            source_pos = data["month_pos"][month] - lag
            released = 0.0
            if source_pos >= 0:
                source_month = data["months"][source_pos]
                released = quicksum(
                    f(data["route_yields"][("B", machine, product)], "good_yield")
                    * production[source_month, "B", machine, product]
                    for stage, machine, route_product in data["routes"]
                    if stage == "B" and route_product == product
                )
            model.addCons(
                inventory[month, product] == previous + released - shipped,
                name=f"inventory_balance[{month},{product}]",
            )

            unreleased = quicksum(
                f(data["route_yields"][("B", machine, product)], "good_yield")
                * production[source_month, "B", machine, product]
                for source_pos_iter, source_month in enumerate(data["months"][: data["month_pos"][month] + 1])
                if source_pos_iter + lag > data["month_pos"][month]
                for stage, machine, route_product in data["routes"]
                if stage == "B" and route_product == product
            )
            model.addCons(
                unreleased <= f(data["quality_release"][product], "max_unreleased_good_units"),
                name=f"release_pipeline[{month},{product}]",
            )

            previous_setup = (
                f(data["campaign_transition"][product], "initial_active")
                if data["month_pos"][month] == 0
                else setup[data["months"][data["month_pos"][month] - 1], product]
            )
            model.addCons(start[month, product] >= setup[month, product] - previous_setup, name=f"start_lb[{month},{product}]")
            model.addCons(start[month, product] <= setup[month, product], name=f"start_setup_ub[{month},{product}]")
            model.addCons(start[month, product] <= 1 - previous_setup, name=f"start_prev_ub[{month},{product}]")
            model.addCons(continuation[month, product] <= setup[month, product], name=f"cont_setup_ub[{month},{product}]")
            model.addCons(continuation[month, product] <= previous_setup, name=f"cont_prev_ub[{month},{product}]")
            model.addCons(
                continuation[month, product] >= setup[month, product] + previous_setup - 1,
                name=f"cont_lb[{month},{product}]",
            )

            min_run = int(float(data["campaign_transition"][product]["min_run_months"]))
            start_pos = data["month_pos"][month]
            run_months = data["months"][start_pos : min(start_pos + min_run, len(data["months"]))]
            model.addCons(
                quicksum(setup[run_month, product] for run_month in run_months)
                >= len(run_months) * start[month, product],
                name=f"min_run[{month},{product}]",
            )

        for machine in data["machines"]:
            used = quicksum(
                f(data["routes"][(stage, route_machine, product)], "hours_per_unit")
                * production[month, stage, route_machine, product]
                for stage, route_machine, product in data["routes"]
                if route_machine == machine
            ) + quicksum(
                f(data["setup_hours"][(stage, setup_machine, product)], "setup_hours") * setup[month, product]
                for stage, setup_machine, product in data["setup_hours"]
                if setup_machine == machine
            )
            cap = data["capacity"][(month, machine)]
            model.addCons(used <= f(cap, "regular_hours") + overtime[month, machine], name=f"machine_capacity[{month},{machine}]")

        for material in data["materials"]:
            used = quicksum(
                f(data["bom"][(product, material)], "units_per_finished_unit")
                * quicksum(
                    production[month, "B", machine, product]
                    for stage, machine, route_product in data["routes"]
                    if stage == "B" and route_product == product
                )
                for product in data["products"]
                if (product, material) in data["bom"]
            )
            reserve = f(data["material_reserves"][(month, material)], "min_unused_units")
            model.addCons(
                used <= f(data["material_avail"][(month, material)], "available_units") - reserve,
                name=f"material[{month},{material}]",
            )

        for product in data["products"]:
            for channel in data["channels"]:
                demand = f(data["demand"][(month, product, channel)], "max_demand_units")
                service = f(data["service"][(channel, product)], "min_service_fraction")
                model.addCons(shipment[month, product, channel] >= service * demand, name=f"service[{month},{product},{channel}]")

        crew_groups = sorted({key[1] for key in data["crew_capacity"]})
        for crew_group in crew_groups:
            model.addCons(
                quicksum(
                    f(data["campaign_transition"][product], "cold_start_crew_units") * start[month, product]
                    + f(data["campaign_transition"][product], "continuation_crew_units") * continuation[month, product]
                    for product in data["products"]
                )
                <= f(data["crew_capacity"][(month, crew_group)], "available_units"),
                name=f"setup_crew[{month},{crew_group}]",
            )

        families = sorted({row["product_family"] for row in data["products"].values()})
        for family in families:
            model.addCons(
                quicksum(
                    setup[month, product]
                    for product, row in data["products"].items()
                    if row["product_family"] == family
                ) <= f(data["family_limits"][(month, family)], "max_active_products"),
                name=f"family_campaign[{month},{family}]",
            )

    for row in data["contracts"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        months = data["months"][start : end + 1]
        model.addCons(
            quicksum(shipment[month, row["product_id"], row["channel_id"]] for month in months)
            >= f(row, "min_total_units"),
            name=f"contract[{row['contract_id']}]",
        )

    for row in data["conflicts"]:
        month = row["month"]
        p1 = row["product_id"]
        p2 = row["conflict_product_id"]
        model.addCons(
            setup[month, p1] + setup[month, p2] <= f(row, "max_simultaneous_setups"),
            name=f"cleaning_conflict[{month},{p1},{p2}]",
        )

    for product in data["products"]:
        model.addCons(
            inventory[data["months"][-1], product] >= f(data["inventory_policy"][product], "final_min_inventory"),
            name=f"final_inventory[{product}]",
        )

    for row in data["channel_mix"]:
        start = data["month_pos"][row["start_month"]]
        end = data["month_pos"][row["end_month"]]
        months = data["months"][start : end + 1]
        product = row["product_id"]
        channel = row["channel_id"]
        channel_total = quicksum(shipment[month, product, channel] for month in months)
        product_total = quicksum(shipment[month, product, c] for month in months for c in data["channels"])
        model.addCons(channel_total >= f(row, "min_share") * product_total, name=f"mix_min[{row['mix_id']}]")
        model.addCons(channel_total <= f(row, "max_share") * product_total, name=f"mix_max[{row['mix_id']}]")

    return model, data, {"production": production, "shipment": shipment, "setup": setup}


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "month", "stage", "machine", "product", "channel", "quantity"])
        writer.writeheader()
        for (month, stage, machine, product), var in variables["production"].items():
            value = model.getVal(var)
            if abs(value) > 1e-8:
                writer.writerow({
                    "variable": "production",
                    "month": month,
                    "stage": stage,
                    "machine": machine,
                    "product": product,
                    "channel": "",
                    "quantity": value,
                })
        for (month, product, channel), var in variables["shipment"].items():
            value = model.getVal(var)
            if abs(value) > 1e-8:
                writer.writerow({
                    "variable": "shipment",
                    "month": month,
                    "stage": "",
                    "machine": "",
                    "product": product,
                    "channel": channel,
                    "quantity": value,
                })
        for (month, product), var in variables["setup"].items():
            value = model.getVal(var)
            rounded = round(value)
            if abs(value - rounded) <= 1e-6:
                value = rounded
            if abs(value) > 1e-8:
                writer.writerow({
                    "variable": "setup",
                    "month": month,
                    "stage": "",
                    "machine": "",
                    "product": product,
                    "channel": "",
                    "quantity": value,
                })


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    model, data, variables = build_model(env_dir)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    if quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")
    write_solution(output, model, data, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {evaluation}")
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    return {
        "status": status,
        "objective": float(evaluation["profit"]),
        "profit": float(evaluation["profit"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": {
            key: evaluation[key]
            for key in (
                "revenue",
                "raw_material_cost",
                "processing_cost",
                "overtime_cost",
                "setup_cost",
                "holding_cost",
                "restart_penalty_cost",
                "profit",
            )
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_27_medium reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_27_medium_reference_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

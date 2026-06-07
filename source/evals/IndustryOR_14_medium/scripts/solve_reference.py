#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    compute_objective_components,
    effective_limits,
    evaluate,
    f,
    load_data,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    days = data["days"]
    ingredients = data["ingredients"]
    stations = data["prep_stations"]
    config = data["config"]

    model = Model("IndustryOR_14_medium_hardened_prep_inventory_menu")
    serving = {}
    prep = {}
    carryover = {}
    use = {}
    prep_use = {}
    station_open = {}
    allergen_present = {}
    supplier_active = {}
    supplier_delivery = {}

    for day in days:
        for ingredient in ingredients:
            allowed, max_units, _min_units = effective_limits(data, day, ingredient)
            ub = max_units if allowed else 0.0
            serving[day, ingredient] = model.addVar(lb=0.0, ub=ub, vtype="I", name=f"serving[{day},{ingredient}]")
            prep[day, ingredient] = model.addVar(lb=0.0, ub=ub, vtype="I", name=f"prep[{day},{ingredient}]")
            carryover[day, ingredient] = model.addVar(lb=0.0, vtype="I", name=f"carryover[{day},{ingredient}]")
            use[day, ingredient] = model.addVar(lb=0.0, ub=1.0 if allowed else 0.0, vtype="B", name=f"use[{day},{ingredient}]")
            prep_use[day, ingredient] = model.addVar(lb=0.0, ub=1.0 if allowed else 0.0, vtype="B", name=f"prep_use[{day},{ingredient}]")
        for station in stations:
            station_open[day, station] = model.addVar(vtype="B", name=f"station_open[{day},{station}]")
            for rule_station, family in data["allergen_cleaning"]:
                if rule_station == station:
                    allergen_present[day, station, family] = model.addVar(
                        vtype="B",
                        name=f"allergen_present[{day},{station},{family}]",
                    )
        for supplier in data["supplier_ids"]:
            supplier_delivery[day, supplier] = model.addVar(vtype="B", name=f"supplier_delivery[{day},{supplier}]")
    for supplier in data["supplier_ids"]:
        supplier_active[supplier] = model.addVar(vtype="B", name=f"supplier_active[{supplier}]")

    model.setObjective(
        quicksum(
            f(row, "protein_g_per_100g") * serving[day, ingredient]
            for day in days
            for ingredient, row in ingredients.items()
        ),
        "maximize",
    )

    for day_idx, day in enumerate(days):
        day_row = data["day_rows"][day]
        daily_units = quicksum(serving[day, ingredient] for ingredient in ingredients)
        daily_prep_cost = quicksum(f(row, "cost_per_100g") * prep[day, ingredient] for ingredient, row in ingredients.items())
        model.addCons(daily_units >= f(day_row, "weight_min_units"), name=f"weight_min[{day}]")
        model.addCons(daily_units <= f(day_row, "weight_max_units"), name=f"weight_max[{day}]")
        model.addCons(daily_prep_cost <= f(day_row, "daily_budget_cap"), name=f"daily_prep_budget[{day}]")

        for ingredient, row in ingredients.items():
            allowed, max_units, min_units = effective_limits(data, day, ingredient)
            previous = 0.0 if day_idx == 0 else carryover[days[day_idx - 1], ingredient]
            model.addCons(carryover[day, ingredient] == previous + prep[day, ingredient] - serving[day, ingredient], name=f"carryover_balance[{day},{ingredient}]")
            model.addCons(carryover[day, ingredient] <= f(row, "max_carryover_units"), name=f"carryover_max[{day},{ingredient}]")
            if int(float(row["carryover_allowed"])) == 0:
                model.addCons(carryover[day, ingredient] == 0.0, name=f"no_carryover[{day},{ingredient}]")
            if day_idx == len(days) - 1:
                model.addCons(carryover[day, ingredient] == 0.0, name=f"terminal_carryover[{ingredient}]")
            if not allowed:
                model.addCons(serving[day, ingredient] == 0.0)
                model.addCons(prep[day, ingredient] == 0.0)
                model.addCons(use[day, ingredient] == 0.0)
                model.addCons(prep_use[day, ingredient] == 0.0)
                continue
            model.addCons(serving[day, ingredient] <= max_units * use[day, ingredient], name=f"use_upper[{day},{ingredient}]")
            model.addCons(serving[day, ingredient] >= min_units * use[day, ingredient], name=f"use_lower[{day},{ingredient}]")
            model.addCons(prep[day, ingredient] <= max_units * prep_use[day, ingredient], name=f"prep_upper[{day},{ingredient}]")
            model.addCons(prep[day, ingredient] >= min_units * prep_use[day, ingredient], name=f"prep_lower[{day},{ingredient}]")

        protein_items = [i for i, row in ingredients.items() if row["food_group"] == "protein"]
        vegetable_items = [i for i, row in ingredients.items() if row["food_group"] == "vegetable"]
        green_items = [i for i in vegetable_items if ingredients[i]["color_group"] == "green"]
        warm_items = [i for i in vegetable_items if ingredients[i]["color_group"] == "warm"]
        model.addCons(quicksum(use[day, i] for i in protein_items) >= int(config["min_daily_protein_types"]), name=f"protein_variety[{day}]")
        model.addCons(quicksum(use[day, i] for i in vegetable_items) >= int(config["min_daily_vegetable_types"]), name=f"vegetable_variety[{day}]")
        model.addCons(quicksum(use[day, i] for i in green_items) >= int(config["min_daily_green_vegetable_types"]), name=f"green_variety[{day}]")
        model.addCons(quicksum(use[day, i] for i in warm_items) >= int(config["min_daily_warm_vegetable_types"]), name=f"warm_variety[{day}]")

        max_share = float(config["max_single_protein_fraction"])
        for ingredient in protein_items:
            model.addCons(serving[day, ingredient] <= max_share * daily_units, name=f"protein_share[{day},{ingredient}]")

        for rule in data["day_menu_profile_requirements"]:
            if rule["day"] != day:
                continue
            attribute = rule["attribute"]
            value = rule["attribute_value"]
            matching_units = quicksum(
                serving[day, ingredient]
                for ingredient, item in ingredients.items()
                if item.get(attribute) == value
            )
            if rule["min_serving_units"].strip():
                model.addCons(matching_units >= float(rule["min_serving_units"]), name=f"profile_min[{day},{attribute},{value}]")
            if rule["max_serving_units"].strip():
                model.addCons(matching_units <= float(rule["max_serving_units"]), name=f"profile_max[{day},{attribute},{value}]")

        for station in stations:
            load = quicksum(prep[day, ingredient] for ingredient, row in ingredients.items() if row["prep_station"] == station)
            cleanout = quicksum(
                data["allergen_cleaning"][(station, family)] * allergen_present[day, station, family]
                for rule_station, family in data["allergen_cleaning"]
                if rule_station == station
            )
            cap = data["prep_capacity"][(day, station)]
            min_load = f(data["shift_rules"][(day, station)], "min_units_if_open")
            model.addCons(load + cleanout <= cap * station_open[day, station], name=f"station_cap[{day},{station}]")
            model.addCons(load >= min_load * station_open[day, station], name=f"station_min[{day},{station}]")
            for rule_station, family in data["allergen_cleaning"]:
                if rule_station != station:
                    continue
                model.addCons(
                    allergen_present[day, station, family] <= station_open[day, station],
                    name=f"allergen_station_link[{day},{station},{family}]",
                )
                for ingredient, row in ingredients.items():
                    if row["prep_station"] == station and row["allergen_family"] == family:
                        model.addCons(
                            prep[day, ingredient] <= effective_limits(data, day, ingredient)[1] * allergen_present[day, station, family],
                            name=f"allergen_prep_link[{day},{station},{family},{ingredient}]",
                        )
        model.addCons(
            quicksum(station_open[day, station] for station in stations) <= int(config["max_active_prep_stations_per_day"]),
            name=f"active_station_cap[{day}]",
        )

        for supplier in data["supplier_ids"]:
            supplier_ingredients = [i for i, row in ingredients.items() if row["supplier_id"] == supplier]
            day_units = quicksum(prep[day, ingredient] for ingredient in supplier_ingredients)
            big_m = sum(effective_limits(data, day, ingredient)[1] for ingredient in supplier_ingredients)
            window = data["supplier_windows"][(day, supplier)]
            window_cap = f(window, "max_units") if int(float(window["allowed"])) == 1 else 0.0
            model.addCons(day_units <= min(big_m, window_cap) * supplier_delivery[day, supplier], name=f"supplier_delivery_link[{day},{supplier}]")
            model.addCons(supplier_delivery[day, supplier] <= supplier_active[supplier], name=f"supplier_active_link[{day},{supplier}]")
            if int(float(window["allowed"])) == 0:
                model.addCons(supplier_delivery[day, supplier] == 0.0, name=f"supplier_window_closed[{day},{supplier}]")

        for (capacity_day, zone), row in data["receiving_capacity"].items():
            if capacity_day != day:
                continue
            zone_suppliers = [
                supplier for supplier in data["supplier_ids"]
                if data["supplier_windows"][(day, supplier)]["storage_zone"] == zone
            ]
            model.addCons(
                quicksum(
                    prep[day, ingredient]
                    for supplier in zone_suppliers
                    for ingredient, ingredient_row in ingredients.items()
                    if ingredient_row["supplier_id"] == supplier
                )
                <= f(row, "max_units"),
                name=f"receiving_zone_units[{day},{zone}]",
            )
            model.addCons(
                quicksum(supplier_delivery[day, supplier] for supplier in zone_suppliers)
                <= int(float(row["max_supplier_deliveries"])),
                name=f"receiving_zone_deliveries[{day},{zone}]",
            )

    model.addCons(
        quicksum(f(row, "cost_per_100g") * prep[day, ingredient] for day in days for ingredient, row in ingredients.items())
        <= float(config["weekly_budget_cap"]),
        name="weekly_prep_budget",
    )
    for ingredient, row in ingredients.items():
        model.addCons(quicksum(serving[day, ingredient] for day in days) <= f(row, "weekly_max_units"), name=f"weekly_units[{ingredient}]")
        model.addCons(quicksum(use[day, ingredient] for day in days) <= int(float(row["weekly_max_days"])), name=f"weekly_days[{ingredient}]")

    seafood_days = quicksum(use[day, ingredient] for day in days for ingredient, row in ingredients.items() if row["protein_source"] == "seafood")
    plant_days = quicksum(use[day, ingredient] for day in days for ingredient, row in ingredients.items() if row["protein_source"] == "plant")
    model.addCons(seafood_days >= int(config["min_seafood_days"]), name="min_seafood_days")
    model.addCons(seafood_days <= int(config["max_seafood_days"]), name="max_seafood_days")
    model.addCons(plant_days >= int(config["min_plant_protein_days"]), name="min_plant_protein_days")

    for supplier, rule in data["supplier_contracts"].items():
        supplier_ingredients = [i for i, row in ingredients.items() if row["supplier_id"] == supplier]
        total = quicksum(prep[day, ingredient] for day in days for ingredient in supplier_ingredients)
        model.addCons(total >= f(rule, "min_weekly_order_units_if_used") * supplier_active[supplier], name=f"supplier_min[{supplier}]")
        model.addCons(total <= f(rule, "max_weekly_order_units") * supplier_active[supplier], name=f"supplier_max[{supplier}]")
        model.addCons(
            quicksum(supplier_delivery[day, supplier] for day in days) <= int(float(rule["max_delivery_days"])),
            name=f"supplier_delivery_days[{supplier}]",
        )

    variables = {
        "serving": serving,
        "prep": prep,
        "carryover": carryover,
    }
    return model, data, variables


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "day", "ingredient", "quantity"])
        writer.writeheader()
        for variable in ["serving", "prep", "carryover"]:
            bucket = variables[variable]
            for day in data["days"]:
                for ingredient in data["ingredients"]:
                    value = model.getVal(bucket[day, ingredient])
                    if value is None or not math.isfinite(float(value)):
                        value = 0.0
                    rounded = round(float(value))
                    if abs(float(value) - rounded) <= 1e-5:
                        value = rounded
                    if abs(float(value)) > 1e-8:
                        writer.writerow(
                            {
                                "variable": variable,
                                "day": day,
                                "ingredient": ingredient,
                                "quantity": value,
                            }
                        )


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
    objective = float(evaluation["profit"])
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    parsed = {"serving": {}, "prep": {}, "carryover": {}}
    for row in csv.DictReader(output.open(newline="")):
        parsed[row["variable"]][(row["day"], row["ingredient"])] = float(row["quantity"])
    return {
        "status": status,
        "objective": objective,
        "profit": objective,
        "best_bound": best_bound,
        "mip_gap": float(model.getGap()) if model.getNSols() else None,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": compute_objective_components(data, {
            key: defaultdict(float, value) for key, value in parsed.items()
        }),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve hardened IndustryOR_14_medium reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_14_medium_reference_solution.csv"))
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

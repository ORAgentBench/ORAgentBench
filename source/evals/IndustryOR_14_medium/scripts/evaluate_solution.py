#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict

ENV_NAME = "IndustryOR_14_medium"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["variable", "day", "ingredient", "quantity"]
VARIABLES = {"serving", "prep", "carryover"}
GREEN_GROUPS = {"green"}
WARM_GROUPS = {"warm"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def keyed(rows: list[dict[str, str]], key: str, table_name: str) -> dict[str, dict[str, str]]:
    result = {}
    for row in rows:
        item = row[key]
        if item in result:
            raise ValueError(f"{table_name}: duplicate {key} {item}")
        result[item] = row
    return result


def load_ingredients(data_dir: Path) -> dict[str, dict[str, str]]:
    catalog = keyed(read_csv(data_dir / "ingredient_catalog.csv"), "ingredient_id", "ingredient_catalog.csv")
    nutrition = keyed(read_csv(data_dir / "ingredient_nutrition.csv"), "ingredient_id", "ingredient_nutrition.csv")
    costs = keyed(read_csv(data_dir / "ingredient_costs.csv"), "ingredient_id", "ingredient_costs.csv")
    limits = keyed(read_csv(data_dir / "ingredient_limits.csv"), "ingredient_id", "ingredient_limits.csv")
    stations = keyed(read_csv(data_dir / "prep_station_assignments.csv"), "ingredient_id", "prep_station_assignments.csv")
    lifecycle = keyed(read_csv(data_dir / "prep_lifecycle.csv"), "ingredient_id", "prep_lifecycle.csv")
    allergens = keyed(read_csv(data_dir / "allergen_notes.csv"), "ingredient_id", "allergen_notes.csv")
    supplier_rows = read_csv(data_dir / "supplier_catalog.csv")
    suppliers = {}
    for row in supplier_rows:
        ingredient = row["ingredient_id"]
        if ingredient in suppliers:
            raise ValueError(f"supplier_catalog.csv: duplicate ingredient_id {ingredient}")
        suppliers[ingredient] = row

    expected = set(catalog)
    for table_name, table in [
        ("ingredient_nutrition.csv", nutrition),
        ("ingredient_costs.csv", costs),
        ("ingredient_limits.csv", limits),
        ("prep_station_assignments.csv", stations),
        ("prep_lifecycle.csv", lifecycle),
        ("allergen_notes.csv", allergens),
        ("supplier_catalog.csv", suppliers),
    ]:
        if set(table) != expected:
            missing = sorted(expected - set(table))
            extra = sorted(set(table) - expected)
            raise ValueError(f"{table_name}: ingredient ids do not match catalog; missing={missing}, extra={extra}")

    ingredients = {}
    for ingredient, row in catalog.items():
        merged = {}
        for source in [row, nutrition[ingredient], costs[ingredient], limits[ingredient], stations[ingredient], lifecycle[ingredient], allergens[ingredient], suppliers[ingredient]]:
            merged.update(source)
        ingredients[ingredient] = merged
    return ingredients


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)
    day_rows = sorted(read_csv(data_dir / "days.csv"), key=lambda r: int(r["day_index"]))
    ingredients = load_ingredients(data_dir)
    overrides = {(row["day"], row["ingredient_id"]): row for row in read_csv(data_dir / "day_ingredient_overrides.csv")}
    prep_capacity = {(row["day"], row["prep_station"]): float(row["max_units"]) for row in read_csv(data_dir / "prep_capacity.csv")}
    shift_rules = {(row["day"], row["prep_station"]): row for row in read_csv(data_dir / "prep_shift_rules.csv")}
    suppliers = {row["supplier_id"]: row for row in read_csv(data_dir / "supplier_contracts.csv")}
    allergen_cleaning = {
        (row["prep_station"], row["allergen_family"]): float(row["cleanout_units"])
        for row in read_csv(data_dir / "allergen_cleaning_rules.csv")
    }
    supplier_windows = {
        (row["day"], row["supplier_id"]): row
        for row in read_csv(data_dir / "supplier_receiving_windows.csv")
    }
    receiving_capacity = {
        (row["day"], row["storage_zone"]): row
        for row in read_csv(data_dir / "receiving_capacity.csv")
    }
    day_menu_profile_requirements = read_csv(data_dir / "day_menu_profile_requirements.csv")
    return {
        "config": config,
        "days": [row["day"] for row in day_rows],
        "day_rows": {row["day"]: row for row in day_rows},
        "ingredients": ingredients,
        "overrides": overrides,
        "prep_capacity": prep_capacity,
        "prep_stations": sorted({row["prep_station"] for row in ingredients.values()}),
        "shift_rules": shift_rules,
        "supplier_contracts": suppliers,
        "supplier_ids": sorted(suppliers),
        "allergen_cleaning": allergen_cleaning,
        "supplier_windows": supplier_windows,
        "receiving_capacity": receiving_capacity,
        "day_menu_profile_requirements": day_menu_profile_requirements,
    }


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def active(value: float, tol: float) -> bool:
    return value > tol


def effective_limits(data: dict, day: str, ingredient: str) -> tuple[bool, float, float]:
    row = data["ingredients"][ingredient]
    allowed = True
    max_units = f(row, "default_max_units_per_day")
    min_units = f(row, "min_units_if_used")
    override = data["overrides"].get((day, ingredient))
    if override is not None:
        allowed = int(float(override["allowed"])) == 1
        max_units = float(override["max_units"])
        min_units = float(override["min_units_if_used"])
    return allowed, max_units, min_units


def parse_solution(path: Path, data: dict) -> dict:
    quantities: dict[str, DefaultDict[tuple[str, str], float]] = {
        variable: defaultdict(float) for variable in VARIABLES
    }
    errors = []
    seen = set()
    days = set(data["days"])
    ingredients = set(data["ingredients"])
    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return {"quantities": quantities, "errors": [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]}
        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            day = row["day"].strip()
            ingredient = row["ingredient"].strip()
            key = (variable, day, ingredient)
            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity is not numeric")
                continue
            if variable not in VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue
            if day not in days:
                errors.append(f"Line {line_no}: unknown day {day}")
                continue
            if ingredient not in ingredients:
                errors.append(f"Line {line_no}: unknown ingredient {ingredient}")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: negative quantity {quantity}")
                continue
            if key in seen:
                errors.append(f"Line {line_no}: duplicate row for {variable}/{day}/{ingredient}")
                continue
            seen.add(key)
            quantities[variable][(day, ingredient)] += quantity
    return {"quantities": quantities, "errors": errors}


def compute_objective_components(data: dict, quantities: dict[str, dict[tuple[str, str], float]]) -> dict[str, float]:
    ingredients = data["ingredients"]
    serving = quantities["serving"]
    prep = quantities["prep"]
    total_protein = 0.0
    prep_cost = 0.0
    service_units = 0.0
    prep_units = 0.0
    for day in data["days"]:
        for ingredient, row in ingredients.items():
            total_protein += f(row, "protein_g_per_100g") * serving[(day, ingredient)]
            service_units += serving[(day, ingredient)]
            prep_cost += f(row, "cost_per_100g") * prep[(day, ingredient)]
            prep_units += prep[(day, ingredient)]
    return {
        "protein_grams": total_protein,
        "prep_cost": prep_cost,
        "service_units": service_units,
        "prep_units": prep_units,
    }


def station_cleanout_units(data: dict, day: str, station: str, prep: dict[tuple[str, str], float], tol: float) -> float:
    total = 0.0
    for family in sorted({family for rule_station, family in data["allergen_cleaning"] if rule_station == station}):
        has_family = any(
            row["prep_station"] == station
            and row["allergen_family"] == family
            and active(prep[(day, ingredient)], tol)
            for ingredient, row in data["ingredients"].items()
        )
        if has_family:
            total += data["allergen_cleaning"][(station, family)]
    return total


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    config = data["config"]
    tol = float(config["feasibility_tolerance"])
    int_tol = float(config["integer_tolerance"])
    parsed = parse_solution(solution_path, data)
    q = parsed["quantities"]
    errors = list(parsed["errors"])
    serving = q["serving"]
    prep = q["prep"]
    carryover = q["carryover"]
    days = data["days"]
    ingredients = data["ingredients"]
    stations = data["prep_stations"]

    for day_idx, day in enumerate(days):
        for ingredient, row in ingredients.items():
            for variable, bucket in q.items():
                qty = bucket[(day, ingredient)]
                if not close(qty, round(qty), int_tol):
                    errors.append(f"{variable}[{day},{ingredient}]={qty} is not a whole service unit")

            allowed, max_units, min_units = effective_limits(data, day, ingredient)
            if not allowed and (active(serving[(day, ingredient)], tol) or active(prep[(day, ingredient)], tol)):
                errors.append(f"{day}/{ingredient}: ingredient is not allowed that day")
            if serving[(day, ingredient)] > max_units + tol:
                errors.append(f"{day}/{ingredient}: serving exceeds daily menu max")
            if prep[(day, ingredient)] > max_units + tol:
                errors.append(f"{day}/{ingredient}: prep exceeds daily production max")
            if active(serving[(day, ingredient)], tol) and serving[(day, ingredient)] + tol < min_units:
                errors.append(f"{day}/{ingredient}: serving is below minimum menu batch")
            if active(prep[(day, ingredient)], tol) and prep[(day, ingredient)] + tol < min_units:
                errors.append(f"{day}/{ingredient}: prep is below minimum prep batch")

            previous = 0.0 if day_idx == 0 else carryover[(days[day_idx - 1], ingredient)]
            expected = previous + prep[(day, ingredient)] - serving[(day, ingredient)]
            if not close(carryover[(day, ingredient)], expected, tol):
                errors.append(f"carryover balance failed for {day}/{ingredient}")
            if int(float(row["carryover_allowed"])) == 0 and carryover[(day, ingredient)] > tol:
                errors.append(f"{day}/{ingredient}: carryover is not allowed")
            if carryover[(day, ingredient)] > f(row, "max_carryover_units") + tol:
                errors.append(f"{day}/{ingredient}: carryover exceeds max_carryover_units")
            if day == days[-1] and carryover[(day, ingredient)] > tol:
                errors.append(f"{ingredient}: Friday carryover must be zero")

    weekly_prep_cost = 0.0
    seafood_days = 0
    plant_protein_days = 0
    total_carryover_units = 0.0

    for day in days:
        daily_units = sum(serving[(day, ingredient)] for ingredient in ingredients)
        daily_prep_cost = sum(f(ingredients[ingredient], "cost_per_100g") * prep[(day, ingredient)] for ingredient in ingredients)
        weekly_prep_cost += daily_prep_cost
        total_carryover_units += sum(carryover[(day, ingredient)] for ingredient in ingredients)
        row = data["day_rows"][day]
        if daily_units + tol < f(row, "weight_min_units"):
            errors.append(f"{day}: total service units below minimum")
        if daily_units > f(row, "weight_max_units") + tol:
            errors.append(f"{day}: total service units exceeds maximum")
        if daily_prep_cost > f(row, "daily_budget_cap") + tol:
            errors.append(f"{day}: prep cost exceeds daily budget")

        protein_items = [i for i, item in ingredients.items() if item["food_group"] == "protein" and active(serving[(day, i)], tol)]
        vegetable_items = [i for i, item in ingredients.items() if item["food_group"] == "vegetable" and active(serving[(day, i)], tol)]
        green_items = [i for i in vegetable_items if ingredients[i]["color_group"] in GREEN_GROUPS]
        warm_items = [i for i in vegetable_items if ingredients[i]["color_group"] in WARM_GROUPS]
        if len(protein_items) < int(config["min_daily_protein_types"]):
            errors.append(f"{day}: fewer than required protein types are served")
        if len(vegetable_items) < int(config["min_daily_vegetable_types"]):
            errors.append(f"{day}: fewer than required vegetable types are served")
        if len(green_items) < int(config["min_daily_green_vegetable_types"]):
            errors.append(f"{day}: no required green vegetable variety")
        if len(warm_items) < int(config["min_daily_warm_vegetable_types"]):
            errors.append(f"{day}: no required warm-color vegetable variety")

        max_share = float(config["max_single_protein_fraction"])
        for ingredient in protein_items:
            if serving[(day, ingredient)] > max_share * daily_units + tol:
                errors.append(f"{day}/{ingredient}: exceeds maximum single-protein share")

        for rule in data["day_menu_profile_requirements"]:
            if rule["day"] != day:
                continue
            attribute = rule["attribute"]
            value = rule["attribute_value"]
            matching_units = sum(
                serving[(day, ingredient)]
                for ingredient, item in ingredients.items()
                if item.get(attribute) == value
            )
            if rule["min_serving_units"].strip() and matching_units + tol < float(rule["min_serving_units"]):
                errors.append(f"{day}: {attribute}={value} serving units below menu-profile minimum")
            if rule["max_serving_units"].strip() and matching_units > float(rule["max_serving_units"]) + tol:
                errors.append(f"{day}: {attribute}={value} serving units exceed menu-profile maximum")

        active_stations = 0
        for station in stations:
            load = sum(prep[(day, ingredient)] for ingredient, item in ingredients.items() if item["prep_station"] == station)
            cleanout = station_cleanout_units(data, day, station, prep, tol)
            cap = data["prep_capacity"].get((day, station), 0.0)
            if load + cleanout > cap + tol:
                errors.append(f"{day}/{station}: prep load plus allergen cleanout exceeds capacity")
            if active(load, tol):
                active_stations += 1
                min_load = f(data["shift_rules"][(day, station)], "min_units_if_open")
                if load + tol < min_load:
                    errors.append(f"{day}/{station}: open station load below minimum")
        if active_stations > int(config["max_active_prep_stations_per_day"]):
            errors.append(f"{day}: too many prep stations are opened")

        if any(ingredients[i]["protein_source"] == "seafood" and active(serving[(day, i)], tol) for i in ingredients):
            seafood_days += 1
        if any(ingredients[i]["protein_source"] == "plant" and active(serving[(day, i)], tol) for i in ingredients):
            plant_protein_days += 1

    if weekly_prep_cost > float(config["weekly_budget_cap"]) + tol:
        errors.append("weekly prep cost exceeds cap")
    if seafood_days < int(config["min_seafood_days"]):
        errors.append(f"seafood appears on only {seafood_days} days")
    if seafood_days > int(config["max_seafood_days"]):
        errors.append(f"seafood appears on {seafood_days} days")
    if plant_protein_days < int(config["min_plant_protein_days"]):
        errors.append(f"plant protein appears on only {plant_protein_days} days")

    for ingredient, row in ingredients.items():
        total_served = sum(serving[(day, ingredient)] for day in days)
        used_days = sum(1 for day in days if active(serving[(day, ingredient)], tol))
        if total_served > f(row, "weekly_max_units") + tol:
            errors.append(f"{ingredient}: weekly served units exceed cap")
        if used_days > int(float(row["weekly_max_days"])):
            errors.append(f"{ingredient}: appears on too many service days")

    supplier_diagnostics = {}
    for supplier_id, rule in data["supplier_contracts"].items():
        supplier_ingredients = [i for i, item in ingredients.items() if item["supplier_id"] == supplier_id]
        total = sum(prep[(day, ingredient)] for day in days for ingredient in supplier_ingredients)
        delivery_days = sum(
            1 for day in days
            if sum(prep[(day, ingredient)] for ingredient in supplier_ingredients) > tol
        )
        supplier_diagnostics[supplier_id] = {"units": total, "delivery_days": delivery_days}
        if total > tol:
            if total + tol < f(rule, "min_weekly_order_units_if_used"):
                errors.append(f"{supplier_id}: weekly prep units below supplier minimum")
            if total > f(rule, "max_weekly_order_units") + tol:
                errors.append(f"{supplier_id}: weekly prep units exceed supplier maximum")
            if delivery_days > int(float(rule["max_delivery_days"])):
                errors.append(f"{supplier_id}: too many delivery/prep days")

    for day in days:
        zone_units = defaultdict(float)
        zone_deliveries = defaultdict(int)
        for supplier_id in data["supplier_ids"]:
            supplier_ingredients = [i for i, item in ingredients.items() if item["supplier_id"] == supplier_id]
            day_units = sum(prep[(day, ingredient)] for ingredient in supplier_ingredients)
            window = data["supplier_windows"][(day, supplier_id)]
            allowed = int(float(window["allowed"])) == 1
            zone = window["storage_zone"]
            if active(day_units, tol):
                if not allowed:
                    errors.append(f"{day}/{supplier_id}: supplier receiving window is closed")
                if day_units > f(window, "max_units") + tol:
                    errors.append(f"{day}/{supplier_id}: delivery exceeds supplier day maximum")
                zone_deliveries[zone] += 1
                zone_units[zone] += day_units
        for (capacity_day, zone), row in data["receiving_capacity"].items():
            if capacity_day != day:
                continue
            if zone_units[zone] > f(row, "max_units") + tol:
                errors.append(f"{day}/{zone}: receiving units exceed dock capacity")
            if zone_deliveries[zone] > int(float(row["max_supplier_deliveries"])):
                errors.append(f"{day}/{zone}: too many supplier deliveries")

    components = compute_objective_components(data, q)
    return {
        "feasible": not errors,
        "errors": errors,
        "error_count": len(errors),
        "profit": components["protein_grams"],
        "objective": components["protein_grams"],
        "objective_sense": "maximize",
        "total_protein_grams": components["protein_grams"],
        "total_cost": components["prep_cost"],
        "total_service_units": components["service_units"],
        "total_prep_units": components["prep_units"],
        "total_carryover_units": total_carryover_units,
        "seafood_days": seafood_days,
        "plant_protein_days": plant_protein_days,
        "supplier_diagnostics": supplier_diagnostics,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate an IndustryOR_14_medium solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--summary-only", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = evaluate(args.solution, args.env_dir)
    if args.summary_only:
        result = {
            key: result[key]
            for key in [
                "feasible",
                "objective",
                "total_cost",
                "total_carryover_units",
                "supplier_diagnostics",
                "error_count",
                "errors",
            ]
        }
        result["errors"] = result["errors"][:20]
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["feasible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

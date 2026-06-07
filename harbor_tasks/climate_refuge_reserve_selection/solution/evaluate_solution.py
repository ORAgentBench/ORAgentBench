#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "climate_refuge_reserve_selection"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["parcel_id", "action"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    parcels = {row["parcel_id"]: row for row in read_csv(data_dir / "parcels.csv")}
    actions = {row["action"]: row for row in read_csv(data_dir / "actions.csv")}
    features = {row["feature_id"]: row for row in read_csv(data_dir / "features.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    links = {}
    parcel_links: dict[str, list[str]] = defaultdict(list)
    for row in read_csv(data_dir / "parcel_feature_habitat.csv"):
        links[row["parcel_id"], row["feature_id"]] = row
        parcel_links[row["parcel_id"]].append(row["feature_id"])
    conflicts = [(row["parcel_id_1"], row["parcel_id_2"]) for row in read_csv(data_dir / "parcel_conflicts.csv")]
    regions = {row["region"]: row for row in read_csv(data_dir / "region_requirements.csv")}
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "parcels": parcels,
        "actions": actions,
        "features": features,
        "scenarios": scenarios,
        "links": links,
        "parcel_links": parcel_links,
        "conflicts": conflicts,
        "regions": regions,
        "config": config,
    }


def action_allowed(parcel: dict[str, str], action: str) -> bool:
    if action == "migration_easement":
        return parcel.get("easement_allowed") == "1"
    return parcel.get(f"{action}_allowed") == "1"


def scenario_factor(parcel: dict[str, str], action: dict[str, str], scenario: dict[str, str], feature: dict[str, str]) -> float:
    sea = float(scenario["sea_level_stress"])
    salinity = float(scenario["salinity_shift"])
    development = float(scenario["development_pressure"])
    restoration = float(scenario["restoration_success"])
    resilience = float(parcel["salinity_resilience"])
    factor = float(action["habitat_multiplier"]) * (0.76 + 0.24 * resilience / salinity)
    if action["action"] == "restore":
        factor *= restoration
    if action["action"] == "migration_easement":
        factor *= float(action["upland_multiplier"]) * (0.82 + 0.18 * float(parcel["upland_migration_index"])) / sea
    elif feature["taxon_group"] in {"mammal", "plant"}:
        factor *= 0.86 + 0.14 * float(parcel["upland_migration_index"])
    if parcel["owner_type"] == "fragmented":
        factor /= development
    if feature["home_region"] == parcel["region"]:
        factor *= 1.08
    return factor


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    errors: list[str] = []
    selected: dict[str, str] = {}

    try:
        with solution_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                return {
                    "environment": ENV_NAME,
                    "feasible": False,
                    "errors": [f"Solution columns must be exactly {COLUMNS}"],
                    "error_count": 1,
                }
            for line_no, row in enumerate(reader, start=2):
                parcel_id = row["parcel_id"].strip()
                action = row["action"].strip()
                if parcel_id not in data["parcels"]:
                    errors.append(f"Line {line_no}: unknown parcel_id {parcel_id}")
                    continue
                if action not in data["actions"]:
                    errors.append(f"Line {line_no}: unknown action {action}")
                    continue
                if parcel_id in selected:
                    errors.append(f"Line {line_no}: duplicate parcel {parcel_id}")
                    continue
                if not action_allowed(data["parcels"][parcel_id], action):
                    errors.append(f"Line {line_no}: action {action} is not allowed for {parcel_id}")
                selected[parcel_id] = action
    except FileNotFoundError:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Solution file not found: {solution_path}"],
            "error_count": 1,
        }

    capital = 0.0
    maintenance = 0.0
    staff = 0.0
    nursery = 0.0
    region_selected = defaultdict(int)
    region_public = defaultdict(int)
    region_staff = defaultdict(float)
    corridor_count = 0
    action_counts = defaultdict(int)
    for parcel_id, action_name in selected.items():
        parcel = data["parcels"][parcel_id]
        action = data["actions"][action_name]
        action_counts[action_name] += 1
        capital += float(parcel["acquisition_cost"]) * float(action["fixed_cost_multiplier"])
        maintenance += float(parcel["annual_maintenance_cost"]) * float(action["maintenance_multiplier"])
        staff_days = float(parcel["staff_days"]) * float(action["staff_multiplier"])
        staff += staff_days
        nursery += float(action["nursery_units"])
        region_selected[parcel["region"]] += 1
        region_staff[parcel["region"]] += staff_days
        if parcel["public_access"] == "1":
            region_public[parcel["region"]] += 1
        if parcel["migration_corridor"] == "1":
            corridor_count += 1

    cfg = data["config"]
    if capital > float(cfg["capital_budget"]) + tol:
        errors.append("capital budget exceeded")
    if maintenance > float(cfg["annual_maintenance_budget"]) + tol:
        errors.append("annual maintenance budget exceeded")
    if staff > float(cfg["staff_day_budget"]) + tol:
        errors.append("staff-day budget exceeded")
    if nursery > float(cfg["nursery_unit_budget"]) + tol:
        errors.append("restoration nursery-unit budget exceeded")
    if len(selected) < int(cfg["minimum_selected_parcels"]):
        errors.append("too few selected parcels")
    if len(selected) > int(cfg["maximum_selected_parcels"]):
        errors.append("too many selected parcels")
    if corridor_count < int(cfg["minimum_migration_corridors"]):
        errors.append("too few selected migration-corridor parcels")
    if action_counts["protect"] < int(cfg["minimum_protect_actions"]):
        errors.append("too few permanent protection actions")
    if action_counts["migration_easement"] < int(cfg["minimum_migration_easement_actions"]):
        errors.append("too few migration-easement actions")
    if action_counts["restore"] > int(cfg["maximum_restore_actions"]):
        errors.append("too many restoration actions")

    for region, row in data["regions"].items():
        if region_selected[region] < int(row["min_selected"]):
            errors.append(f"{region} misses minimum selected parcels")
        if region_selected[region] > int(row["max_selected"]):
            errors.append(f"{region} exceeds maximum selected parcels")
        if region_public[region] < int(row["min_public_access"]):
            errors.append(f"{region} misses public-access parcel requirement")
        if region_staff[region] > float(row["staff_day_cap"]) + tol:
            errors.append(f"{region} staff-day cap exceeded")
    for a, b in data["conflicts"]:
        if a in selected and b in selected:
            errors.append(f"conflicting parcels both selected: {a},{b}")

    expected_value = 0.0
    robust_floor = None
    scenario_details = {}
    for scenario_id, scenario in data["scenarios"].items():
        covered_value = 0.0
        priority_total = 0.0
        priority_covered = 0.0
        covered_features = 0
        for feature_id, feature in data["features"].items():
            contribution = 0.0
            for parcel_id, action_name in selected.items():
                link = data["links"].get((parcel_id, feature_id))
                if not link:
                    continue
                parcel = data["parcels"][parcel_id]
                action = data["actions"][action_name]
                contribution += (
                    float(link["base_habitat_units"])
                    * float(link["connectivity_factor"])
                    * scenario_factor(parcel, action, scenario, feature)
                )
            target = float(feature["base_target_units"]) * (0.92 + 0.10 * float(scenario["sea_level_stress"]))
            feature_value = float(feature["conservation_value"]) * float(feature["vulnerability_weight"])
            if float(feature["priority_min_rate"]) > 0:
                priority_total += feature_value
            if contribution + tol >= target:
                covered_features += 1
                covered_value += feature_value
                if float(feature["priority_min_rate"]) > 0:
                    priority_covered += feature_value
        if priority_total > tol:
            priority_rate = priority_covered / priority_total
            floor = max(float(feature["priority_min_rate"]) for feature in data["features"].values() if float(feature["priority_min_rate"]) > 0)
            if priority_rate + tol < floor:
                errors.append(f"{scenario_id} misses priority feature coverage floor")
        else:
            priority_rate = 1.0
        expected_value += float(scenario["probability"]) * covered_value
        robust_floor = covered_value if robust_floor is None else min(robust_floor, covered_value)
        scenario_details[scenario_id] = {
            "covered_value": covered_value,
            "covered_features": covered_features,
            "priority_rate": priority_rate,
        }
    robust_floor = robust_floor or 0.0
    benefit = float(cfg["benefit_scale"]) * (expected_value + float(cfg["robust_floor_weight"]) * robust_floor)
    cost = float(cfg["cost_scale"]) * (capital + 3.0 * maintenance)
    profit = benefit - cost
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "profit": profit,
        "objective": profit,
        "expected_covered_value": expected_value,
        "robust_floor_value": robust_floor,
        "benefit": benefit,
        "total_cost": cost,
        "capital_used": capital,
        "maintenance_used": maintenance,
        "staff_days_used": staff,
        "nursery_units_used": nursery,
        "selected_parcels": len(selected),
        "corridor_parcels": corridor_count,
        "action_counts": dict(action_counts),
        "scenario_details": scenario_details,
        "errors": errors[:50],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

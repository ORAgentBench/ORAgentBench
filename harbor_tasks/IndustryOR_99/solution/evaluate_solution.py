#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path


ENV_NAME = "IndustryOR_99"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
SOLUTION_COLUMNS = ["component_id", "spare_level"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def keyed(rows: list[dict[str, str]], key: str, table_name: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row[key].strip()
        if value in result:
            raise ValueError(f"{table_name}: duplicate key {value}")
        row[key] = value
        result[value] = row
    return result


def f(row: dict[str, str], key: str, default: float | None = None) -> float:
    value = row.get(key, "")
    if str(value).strip() == "" and default is not None:
        return default
    return float(value)


def i(row: dict[str, str], key: str) -> int:
    return int(row[key])


def b(row: dict[str, str], key: str) -> bool:
    return str(row[key]).strip() in {"1", "true", "True", "yes", "YES"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    components = keyed(read_csv(data_dir / "components.csv"), "component_id", "components.csv")
    mission_profiles = keyed(read_csv(data_dir / "mission_profiles.csv"), "profile_id", "mission_profiles.csv")
    reliability_rows = read_csv(data_dir / "reliability_by_spare_level.csv")
    reliability: dict[tuple[str, int], float] = {}
    for row in reliability_rows:
        key = (row["component_id"].strip(), int(row["spare_level"]))
        if key in reliability:
            raise ValueError(f"reliability_by_spare_level.csv: duplicate key {key}")
        reliability[key] = float(row["reliability"])
    derating: dict[tuple[str, str], float] = {}
    for row in read_csv(data_dir / "profile_derating.csv"):
        key = (row["profile_id"].strip(), row["component_id"].strip())
        if key in derating:
            raise ValueError(f"profile_derating.csv: duplicate key {key}")
        derating[key] = float(row["derating_factor"])
    return {
        "config": config,
        "components": components,
        "mission_profiles": mission_profiles,
        "reliability": reliability,
        "derating": derating,
        "zone_limits": keyed(read_csv(data_dir / "zone_limits.csv"), "zone_id", "zone_limits.csv"),
        "supplier_limits": keyed(read_csv(data_dir / "supplier_limits.csv"), "supplier", "supplier_limits.csv"),
        "interface_rules": read_csv(data_dir / "interface_balance_rules.csv"),
        "qualification_bundles": read_csv(data_dir / "qualification_bundles.csv"),
        "common_cause_groups": read_csv(data_dir / "common_cause_groups.csv"),
        "maintenance_kits": read_csv(data_dir / "maintenance_kits.csv"),
    }


def parse_solution(path: Path, data: dict) -> tuple[dict[str, int], list[str]]:
    errors: list[str] = []
    choices: dict[str, int] = {}
    component_ids = set(data["components"])
    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return choices, [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            component_id = row["component_id"].strip()
            if component_id not in component_ids:
                errors.append(f"Line {line_no}: unknown component_id {component_id}")
                continue
            if component_id in choices:
                errors.append(f"Line {line_no}: duplicate component_id {component_id}")
                continue
            try:
                spare_level = int(row["spare_level"])
            except ValueError:
                errors.append(f"Line {line_no}: spare_level must be an integer")
                continue
            if (component_id, spare_level) not in data["reliability"]:
                errors.append(f"Line {line_no}: spare_level {spare_level} is not allowed for {component_id}")
                continue
            choices[component_id] = spare_level
    missing = sorted(component_ids - set(choices))
    if missing:
        errors.append(f"Missing component rows: {missing}")
    return choices, errors


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    config = data["config"]
    components = data["components"]
    reliability = data["reliability"]
    profiles = data["mission_profiles"]
    derating = data["derating"]
    tol = float(config["feasibility_tolerance"])
    choices, errors = parse_solution(solution_path, data)

    total_cost = 0.0
    total_weight = 0.0
    total_power = 0.0
    total_spares = 0
    log_reliability = 0.0
    component_reliability: dict[str, float] = {}
    profile_log_reliability = {profile_id: 0.0 for profile_id in profiles}
    zone_area = {zone_id: 0.0 for zone_id in data["zone_limits"]}
    zone_weight = {zone_id: 0.0 for zone_id in data["zone_limits"]}
    supplier_spares = {supplier: 0 for supplier in data["supplier_limits"]}
    supplier_spend = {supplier: 0.0 for supplier in data["supplier_limits"]}
    active_qualification_bundles: list[str] = []

    for component_id, component in components.items():
        if component_id not in choices:
            continue
        spare_level = choices[component_id]
        rel = reliability[(component_id, spare_level)]
        component_reliability[component_id] = rel
        log_reliability += math.log(rel)
        for profile_id in profiles:
            factor_key = (profile_id, component_id)
            if factor_key not in derating:
                errors.append(f"profile_derating.csv is missing {profile_id}/{component_id}")
                continue
            profile_rel = rel * derating[factor_key]
            if profile_rel <= 0:
                errors.append(f"{profile_id}/{component_id}: derated reliability must be positive")
                continue
            profile_log_reliability[profile_id] += math.log(profile_rel)

        qualification = spare_level >= i(component, "high_redundancy_threshold")
        qual_cost = f(component, "qualification_cost") if qualification else 0.0
        qual_weight = f(component, "qualification_weight_kg") if qualification else 0.0
        cost = spare_level * f(component, "unit_cost") + qual_cost
        weight = spare_level * f(component, "unit_weight_kg") + qual_weight
        power = spare_level * f(component, "unit_power_w") * float(config["standby_power_fraction_per_spare"])
        area = spare_level * f(component, "unit_area_cm2")

        total_cost += cost
        total_weight += weight
        total_power += power
        total_spares += spare_level
        zone = component["zone_id"]
        supplier = component["supplier"]
        zone_area[zone] += area
        zone_weight[zone] += weight
        supplier_spares[supplier] += spare_level
        supplier_spend[supplier] += cost

        for bundle in data["qualification_bundles"]:
            if bundle["component_id"].strip() == component_id and spare_level >= i(bundle, "min_spare_level"):
                total_cost += f(bundle, "additional_cost")
                total_weight += f(bundle, "additional_weight_kg")
                active_qualification_bundles.append(bundle["bundle_id"])

        if b(component, "safety_critical") and rel + tol < f(component, "min_required_reliability"):
            errors.append(
                f"{component_id}: reliability {rel} is below safety-critical floor {component['min_required_reliability']}"
            )

    if total_cost > float(config["max_total_cost"]) + tol:
        errors.append(f"total cost {total_cost} exceeds max_total_cost")
    if total_weight > float(config["max_total_weight_kg"]) + tol:
        errors.append(f"total weight {total_weight} exceeds max_total_weight_kg")
    if total_power > float(config["max_standby_power_w"]) + tol:
        errors.append(f"standby power {total_power} exceeds max_standby_power_w")
    if total_spares > int(config["max_total_spares"]):
        errors.append(f"total spares {total_spares} exceeds max_total_spares")

    for zone_id, zone in data["zone_limits"].items():
        if zone_area[zone_id] > f(zone, "max_area_cm2") + tol:
            errors.append(f"{zone_id}: area {zone_area[zone_id]} exceeds max_area_cm2")
        if zone_weight[zone_id] > f(zone, "max_weight_kg") + tol:
            errors.append(f"{zone_id}: weight {zone_weight[zone_id]} exceeds max_weight_kg")

    for supplier, limit in data["supplier_limits"].items():
        if supplier_spares[supplier] > int(limit["max_spare_units"]):
            errors.append(f"{supplier}: spare units {supplier_spares[supplier]} exceeds max_spare_units")
        if supplier_spend[supplier] > f(limit, "max_spend") + tol:
            errors.append(f"{supplier}: spend {supplier_spend[supplier]} exceeds max_spend")

    for group in data["common_cause_groups"]:
        members = [item.strip() for item in group["component_ids"].split("|") if item.strip()]
        active_members = [component_id for component_id in members if choices.get(component_id, 0) > 0]
        active_spares = sum(choices.get(component_id, 0) for component_id in members)
        if active_spares + tol >= f(group, "min_active_spares"):
            suppliers = {components[component_id]["supplier"] for component_id in active_members if component_id in components}
            zones = {components[component_id]["zone_id"] for component_id in active_members if component_id in components}
            if len(suppliers) < int(group["min_suppliers"]):
                errors.append(f"{group['group_id']}: active redundancy uses only {len(suppliers)} supplier(s)")
            if len(zones) < int(group["min_zones"]):
                errors.append(f"{group['group_id']}: active redundancy uses only {len(zones)} zone(s)")

    for kit in data["maintenance_kits"]:
        members = [item.strip() for item in kit["component_ids"].split("|") if item.strip()]
        total = sum(choices.get(component_id, 0) for component_id in members)
        if total + tol < f(kit, "min_total_spares"):
            errors.append(f"{kit['kit_id']}: total spares {total} below service-kit minimum {kit['min_total_spares']}")
        if total > f(kit, "max_total_spares") + tol:
            errors.append(f"{kit['kit_id']}: total spares {total} above service-kit maximum {kit['max_total_spares']}")

    for rule in data["interface_rules"]:
        component_a = rule["component_a"].strip()
        component_b = rule["component_b"].strip()
        if component_a not in choices or component_b not in choices:
            continue
        diff = choices[component_a] - choices[component_b]
        if rule.get("max_abs_spare_difference", "").strip():
            max_abs = int(rule["max_abs_spare_difference"])
            if abs(diff) > max_abs:
                errors.append(f"{rule['rule_id']}: absolute spare difference {abs(diff)} exceeds {max_abs}")
        if rule.get("min_a_minus_b", "").strip():
            min_diff = int(rule["min_a_minus_b"])
            if diff < min_diff:
                errors.append(f"{rule['rule_id']}: spare difference {diff} is below {min_diff}")
        if rule.get("max_a_minus_b", "").strip():
            max_diff = int(rule["max_a_minus_b"])
            if diff > max_diff:
                errors.append(f"{rule['rule_id']}: spare difference {diff} exceeds {max_diff}")

    profile_reliability = {profile_id: math.exp(value) for profile_id, value in profile_log_reliability.items()}
    for profile_id, profile in profiles.items():
        if profile_reliability[profile_id] + tol < f(profile, "min_system_reliability"):
            errors.append(
                f"{profile_id}: profile reliability {profile_reliability[profile_id]} is below minimum {profile['min_system_reliability']}"
            )

    feasible = not errors
    nominal_system_reliability = math.exp(log_reliability) if feasible else None
    worst_profile_reliability = min(profile_reliability.values()) if profile_reliability else None
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "profit": worst_profile_reliability if feasible else None,
        "worst_profile_reliability": worst_profile_reliability if feasible else None,
        "system_reliability": nominal_system_reliability,
        "nominal_system_reliability": nominal_system_reliability if feasible else None,
        "profile_reliability": profile_reliability if feasible else None,
        "log_reliability": log_reliability if feasible else None,
        "component_reliability": component_reliability if feasible else None,
        "total_cost": total_cost if feasible else None,
        "total_weight_kg": total_weight if feasible else None,
        "standby_power_w": total_power if feasible else None,
        "total_spares": total_spares if feasible else None,
        "zone_area_cm2": zone_area if feasible else None,
        "zone_weight_kg": zone_weight if feasible else None,
        "supplier_spares": supplier_spares if feasible else None,
        "supplier_spend": supplier_spend if feasible else None,
        "active_qualification_bundles": active_qualification_bundles if feasible else None,
        "objective_sense": "maximize",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate IndustryOR_99 mission reliability plan.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = evaluate(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

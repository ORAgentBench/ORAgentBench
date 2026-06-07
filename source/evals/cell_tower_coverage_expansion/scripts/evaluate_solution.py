#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path


ENV_NAME = "cell_tower_coverage_expansion"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "tower_id", "area_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "towers": {row["tower_id"]: row for row in read_csv(data_dir / "candidate_towers.csv")},
        "areas": {row["area_id"]: row for row in read_csv(data_dir / "demand_areas.csv")},
        "links": {
            (row["tower_id"], row["area_id"]): row
            for row in read_csv(data_dir / "coverage_links.csv")
        },
        "backhaul": {row["backhaul_group"]: row for row in read_csv(data_dir / "backhaul_groups.csv")},
        "district_requirements": {row["district"]: row for row in read_csv(data_dir / "district_requirements.csv")},
        "type_rules": {row["tower_type"]: row for row in read_csv(data_dir / "tower_type_rules.csv")},
        "interference_pairs": read_csv(data_dir / "interference_pairs.csv"),
        "channel_diversity": {
            row["district"]: row
            for row in read_csv(data_dir / "district_channel_diversity.csv")
        },
    }


def area_value(area: dict[str, str], link: dict[str, str], cfg: dict) -> float:
    base = (
        float(area["population"]) * float(area["resident_value"])
        + float(area["enterprise_devices"]) * float(area["device_value"])
    )
    critical_bonus = 950.0 if int(area["critical_facility"]) else 0.0
    signal_bonus = float(link["signal_score"]) * float(link["demand_mbps"]) * float(cfg["signal_value_multiplier"])
    latency_penalty = max(0.0, float(link["latency_ms"]) - 12.0) * 8.2
    return base + critical_bonus + signal_bonus - latency_penalty


def parse_solution(solution_path: Path, data: dict) -> tuple[dict[str, float], dict[tuple[str, str], float], list[str]]:
    errors: list[str] = []
    build: defaultdict[str, float] = defaultdict(float)
    serve: defaultdict[tuple[str, str], float] = defaultdict(float)
    with solution_path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            return {}, {}, [f"Solution columns must be exactly {COLUMNS}"]
        for line, row in enumerate(reader, start=2):
            row_type = row["row_type"].strip()
            tower_id = row["tower_id"].strip()
            area_id = row["area_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if value < -1e-9:
                errors.append(f"Line {line}: negative value")
                continue
            if row_type == "build":
                if tower_id not in data["towers"] or area_id:
                    errors.append(f"Line {line}: invalid build row")
                    continue
                build[tower_id] += value
            elif row_type == "serve":
                if (tower_id, area_id) not in data["links"]:
                    errors.append(f"Line {line}: invalid serve link")
                    continue
                serve[tower_id, area_id] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")
    return build, serve, errors


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    cfg = data["config"]
    tol = float(cfg["feasibility_tolerance"])
    build, serve, errors = parse_solution(solution_path, data)

    for tower_id in data["towers"]:
        value = build.get(tower_id, 0.0)
        if value > 1.0 + tol:
            errors.append(f"{tower_id} build value exceeds 1")
        if abs(value - round(value)) > 1e-5:
            errors.append(f"{tower_id} build value must be binary")
    for key, value in serve.items():
        if value > 1.0 + tol:
            errors.append(f"{key[0]},{key[1]} serve value exceeds 1")
        if abs(value - round(value)) > 1e-5:
            errors.append(f"{key[0]},{key[1]} serve value must be binary")

    budget = sum(float(row["build_cost_kusd"]) * build.get(tower_id, 0.0) for tower_id, row in data["towers"].items())
    if budget > float(cfg["budget_kusd"]) + tol:
        errors.append("deployment budget exceeded")

    fiber_ready = sum(build.get(tower_id, 0.0) for tower_id, row in data["towers"].items() if int(row["fiber_ready"]))
    backup_power = sum(build.get(tower_id, 0.0) for tower_id, row in data["towers"].items() if int(row["backup_power"]))
    if fiber_ready + tol < float(cfg["min_fiber_ready_towers"]):
        errors.append("not enough fiber-ready towers are activated")
    if backup_power + tol < float(cfg["min_backup_power_towers"]):
        errors.append("not enough backup-power towers are activated")

    served_by_area: defaultdict[str, float] = defaultdict(float)
    served_by_district_population: defaultdict[str, float] = defaultdict(float)
    served_by_district_devices: defaultdict[str, float] = defaultdict(float)
    served_critical_by_district: defaultdict[str, float] = defaultdict(float)
    tower_load: defaultdict[str, float] = defaultdict(float)
    tower_count: defaultdict[str, float] = defaultdict(float)
    backhaul_load: defaultdict[str, float] = defaultdict(float)
    active_channels_by_district: defaultdict[str, set[str]] = defaultdict(set)
    resilient_channels_by_district: defaultdict[str, set[str]] = defaultdict(set)
    score = 0.0

    for (tower_id, area_id), value in serve.items():
        if value <= tol:
            continue
        tower = data["towers"][tower_id]
        area = data["areas"][area_id]
        link = data["links"][tower_id, area_id]
        if build.get(tower_id, 0.0) + tol < value:
            errors.append(f"{area_id} is served from inactive tower {tower_id}")
        if float(link["signal_score"]) + tol < float(area["minimum_signal_score"]):
            errors.append(f"{tower_id},{area_id} signal score is below the area's minimum")
        if int(area["critical_facility"]):
            if float(link["latency_ms"]) > float(cfg["critical_max_latency_ms"]) + tol:
                errors.append(f"{tower_id},{area_id} exceeds critical latency limit")
            if cfg.get("critical_requires_resilient_tower", True) and not (
                int(tower["fiber_ready"]) and int(tower["backup_power"])
            ):
                errors.append(f"{tower_id},{area_id} critical area lacks resilient tower")
        served_by_area[area_id] += value
        served_by_district_population[area["district"]] += float(area["population"]) * value
        served_by_district_devices[area["district"]] += float(area["enterprise_devices"]) * value
        served_critical_by_district[area["district"]] += int(area["critical_facility"]) * value
        tower_load[tower_id] += float(link["demand_mbps"]) * value
        tower_count[tower_id] += value
        backhaul_load[tower["backhaul_group"]] += float(link["demand_mbps"]) * value
        score += area_value(area, link, cfg) * value

    for area_id, value in served_by_area.items():
        if value > 1.0 + tol:
            errors.append(f"{area_id} assigned to more than one tower")

    for tower_id, tower in data["towers"].items():
        if build.get(tower_id, 0.0) > tol:
            active_channels_by_district[tower["district"]].add(tower["radio_channel"])
            if int(tower["fiber_ready"]) and int(tower["backup_power"]):
                resilient_channels_by_district[tower["district"]].add(tower["radio_channel"])
        if tower_count[tower_id] > float(tower["max_area_assignments"]) + tol:
            errors.append(f"{tower_id} exceeds max assigned area count")
        if tower_load[tower_id] > float(tower["capacity_mbps"]) + tol:
            errors.append(f"{tower_id} exceeds throughput capacity")
        score -= build.get(tower_id, 0.0) * float(tower["annual_opex_kusd"]) * float(cfg["opex_penalty_weight"])

    active_backhaul_groups = set()
    for group_id, group in data["backhaul"].items():
        group_towers = [tower_id for tower_id, row in data["towers"].items() if row["backhaul_group"] == group_id]
        active = sum(build.get(tower_id, 0.0) for tower_id in group_towers)
        fiber = sum(build.get(tower_id, 0.0) for tower_id in group_towers if int(data["towers"][tower_id]["fiber_ready"]))
        if active > tol:
            active_backhaul_groups.add(group_id)
        if active > float(group["max_active_towers"]) + tol:
            errors.append(f"{group_id} exceeds active tower limit")
        if fiber + tol < float(group["min_fiber_ready_towers"]):
            errors.append(f"{group_id} has too few fiber-ready towers")
        if backhaul_load[group_id] > float(group["capacity_mbps"]) + tol:
            errors.append(f"{group_id} exceeds backhaul capacity")
    score -= sum(float(data["backhaul"][group]["lease_cost_kusd"]) for group in active_backhaul_groups) * float(cfg["backhaul_lease_penalty_weight"])

    total_critical_population = sum(float(area["population"]) for area in data["areas"].values() if int(area["critical_facility"]))
    served_critical_population = sum(
        float(data["areas"][area_id]["population"]) * min(1.0, served_by_area[area_id])
        for area_id in data["areas"]
        if int(data["areas"][area_id]["critical_facility"])
    )
    if served_critical_population + tol < float(cfg["critical_coverage_floor"]) * total_critical_population:
        errors.append("critical-area population coverage floor is not met")

    for district, rule in data["channel_diversity"].items():
        if len(active_channels_by_district[district]) + tol < int(float(rule["min_active_channels"])):
            errors.append(f"{district} does not activate enough radio channels")
        if len(resilient_channels_by_district[district]) + tol < int(float(rule["min_resilient_channels"])):
            errors.append(f"{district} does not activate enough resilient radio channels")

    for (tower_id, area_id), value in serve.items():
        if value <= tol:
            continue
        tower = data["towers"][tower_id]
        area = data["areas"][area_id]
        if not int(area["critical_facility"]):
            continue
        rule = data["channel_diversity"].get(area["district"])
        if rule and int(float(rule["critical_requires_alt_channel"])):
            backup_channels = resilient_channels_by_district[area["district"]] - {tower["radio_channel"]}
            if not backup_channels:
                errors.append(f"{area_id} critical service lacks an alternate resilient radio channel in {area['district']}")

    for district, req in data["district_requirements"].items():
        district_areas = [area for area in data["areas"].values() if area["district"] == district]
        total_population = sum(float(area["population"]) for area in district_areas)
        if served_by_district_population[district] + tol < float(req["min_population_coverage_share"]) * total_population:
            errors.append(f"{district} population coverage floor is not met")
        if served_by_district_devices[district] + tol < float(req["min_enterprise_devices"]):
            errors.append(f"{district} enterprise-device floor is not met")
        if served_critical_by_district[district] + tol < float(req["min_critical_areas"]):
            errors.append(f"{district} critical-area floor is not met")

    for tower_type, rule in data["type_rules"].items():
        active = sum(build.get(tower_id, 0.0) for tower_id, row in data["towers"].items() if row["tower_type"] == tower_type)
        if active + tol < float(rule["min_active"]):
            errors.append(f"{tower_type} active tower minimum is not met")
        if active > float(rule["max_active"]) + tol:
            errors.append(f"{tower_type} active tower maximum is exceeded")

    for row in data["interference_pairs"]:
        lhs = build.get(row["tower_id"], 0.0) + build.get(row["conflict_tower_id"], 0.0)
        if lhs > float(row["max_built"]) + tol:
            errors.append(f"interference pair {row['tower_id']}/{row['conflict_tower_id']} exceeded")

    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "profit": score,
        "score": score,
        "budget_used_kusd": budget,
        "served_areas": sum(1 for value in served_by_area.values() if value > tol),
        "fiber_ready_towers": fiber_ready,
        "backup_power_towers": backup_power,
        "active_backhaul_groups": len(active_backhaul_groups),
        "errors": errors[:200],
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

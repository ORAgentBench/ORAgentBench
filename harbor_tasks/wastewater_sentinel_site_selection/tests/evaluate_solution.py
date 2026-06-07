#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "wastewater_sentinel_site_selection"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["site_id", "sampler", "weekly_samples"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    sites = {row["site_id"]: row for row in read_csv(data_dir / "candidate_sites.csv")}
    samplers = {row["sampler"]: row for row in read_csv(data_dir / "sampler_methods.csv")}
    tracts = {row["tract_id"]: row for row in read_csv(data_dir / "tracts.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    coverage = {}
    site_tracts: dict[str, list[str]] = defaultdict(list)
    for row in read_csv(data_dir / "site_tract_coverage.csv"):
        key = (row["site_id"], row["tract_id"])
        coverage[key] = row
        site_tracts[row["site_id"]].append(row["tract_id"])
    risk = {
        (row["scenario_id"], row["tract_id"]): row
        for row in read_csv(data_dir / "scenario_tract_risk.csv")
    }
    conflicts = [(row["site_id_1"], row["site_id_2"]) for row in read_csv(data_dir / "adjacency_conflicts.csv")]
    trunk_caps = {row["trunk_group"]: int(row["max_selected"]) for row in read_csv(data_dir / "trunk_group_caps.csv")}
    district_caps = {row["district"]: row for row in read_csv(data_dir / "district_caps.csv")}
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "sites": sites,
        "samplers": samplers,
        "tracts": tracts,
        "scenarios": scenarios,
        "coverage": coverage,
        "site_tracts": site_tracts,
        "risk": risk,
        "conflicts": conflicts,
        "trunk_caps": trunk_caps,
        "district_caps": district_caps,
        "config": config,
    }


def sampler_allowed(site: dict[str, str], sampler: str) -> bool:
    if sampler == "composite":
        return site["composite_allowed"] == "1"
    if sampler == "passive":
        return site["passive_allowed"] == "1"
    return False


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    errors: list[str] = []
    selected: dict[str, tuple[str, int]] = {}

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
                site_id = row["site_id"].strip()
                sampler = row["sampler"].strip()
                if site_id not in data["sites"]:
                    errors.append(f"Line {line_no}: unknown site_id {site_id}")
                    continue
                if sampler not in data["samplers"]:
                    errors.append(f"Line {line_no}: unknown sampler {sampler}")
                    continue
                try:
                    raw_samples = float(row["weekly_samples"])
                except ValueError:
                    errors.append(f"Line {line_no}: weekly_samples is not numeric")
                    continue
                if abs(raw_samples - round(raw_samples)) > tol:
                    errors.append(f"Line {line_no}: weekly_samples must be integer")
                    continue
                samples = int(round(raw_samples))
                if samples < 0:
                    errors.append(f"Line {line_no}: weekly_samples is negative")
                    continue
                if site_id in selected:
                    errors.append(f"Line {line_no}: duplicate site row {site_id}")
                    continue
                if samples == 0:
                    continue
                site = data["sites"][site_id]
                if not sampler_allowed(site, sampler):
                    errors.append(f"Line {line_no}: sampler {sampler} not allowed at {site_id}")
                if samples < int(site["min_weekly_samples"]) or samples > int(site["max_weekly_samples"]):
                    errors.append(f"Line {line_no}: sample count outside site bounds for {site_id}")
                selected[site_id] = (sampler, samples)
    except FileNotFoundError:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Solution file not found: {solution_path}"],
            "error_count": 1,
        }

    total_budget = 0.0
    total_lab = 0.0
    total_field = 0.0
    total_samples = 0
    composite_count = 0
    passive_count = 0
    district_hours = defaultdict(float)
    district_sites = defaultdict(int)
    trunk_selected = defaultdict(int)

    for site_id, (sampler, samples) in selected.items():
        site = data["sites"][site_id]
        method = data["samplers"][sampler]
        total_budget += float(site["setup_cost"]) + float(method["deploy_cost"]) + samples * float(method["per_sample_cost"])
        total_lab += samples * float(method["lab_hours_per_sample"])
        field = float(site["field_base_hours"]) + samples * float(method["field_hours_per_sample"])
        total_field += field
        total_samples += samples
        district_hours[site["district"]] += field
        district_sites[site["district"]] += 1
        trunk_selected[site["trunk_group"]] += 1
        composite_count += 1 if sampler == "composite" else 0
        passive_count += 1 if sampler == "passive" else 0

    cfg = data["config"]
    if total_budget > float(cfg["total_budget"]) + tol:
        errors.append("total budget exceeded")
    if total_lab > float(cfg["weekly_lab_hours"]) + tol:
        errors.append("weekly lab hours exceeded")
    if total_field > float(cfg["weekly_field_hours"]) + tol:
        errors.append("weekly field hours exceeded")
    if total_samples > int(cfg["total_weekly_samples"]):
        errors.append("total weekly sample count exceeded")
    if composite_count > int(cfg["composite_site_limit"]):
        errors.append("composite site limit exceeded")
    if passive_count > int(cfg["passive_site_limit"]):
        errors.append("passive site limit exceeded")
    if len(selected) < int(cfg["minimum_sites"]):
        errors.append("too few selected sites")
    if len(selected) > int(cfg["maximum_sites"]):
        errors.append("too many selected sites")

    for district, row in data["district_caps"].items():
        if district_hours[district] > float(row["field_hours_cap"]) + tol:
            errors.append(f"{district} field hours cap exceeded")
        if district_sites[district] > int(row["max_sites"]):
            errors.append(f"{district} selected-site cap exceeded")
    for trunk, count in trunk_selected.items():
        if count > data["trunk_caps"][trunk]:
            errors.append(f"{trunk} trunk group cap exceeded")
    for a, b in data["conflicts"]:
        if a in selected and b in selected:
            errors.append(f"conflicting adjacent sites both selected: {a},{b}")

    expected_coverage = 0.0
    robust_floor = None
    scenario_details = {}
    for scenario_id, scenario in data["scenarios"].items():
        scenario_score = 0.0
        total_high_vuln_risk = 0.0
        covered_high_vuln_risk = 0.0
        facility_reached = False
        covered_tracts = 0
        for tract_id, tract in data["tracts"].items():
            signal = 0.0
            for site_id, (sampler, samples) in selected.items():
                link = data["coverage"].get((site_id, tract_id))
                if not link:
                    continue
                method = data["samplers"][sampler]
                signal += (
                    samples
                    * float(link["coverage_fraction"])
                    * float(method["detection_multiplier"])
                    * float(scenario["signal_multiplier"])
                    * float(scenario["decay_multiplier"])
                    / float(link["dilution_factor"])
                )
                if sampler == "composite" and link["facility_reach"] == "1":
                    facility_reached = True
            risk_row = data["risk"][scenario_id, tract_id]
            risk_points = float(risk_row["risk_points"])
            if tract["high_vulnerability"] == "1":
                total_high_vuln_risk += risk_points * float(scenario["vulnerability_weight"])
            if signal + tol >= float(risk_row["detection_threshold"]):
                covered_tracts += 1
                weighted = risk_points
                if tract["high_vulnerability"] == "1":
                    weighted *= float(scenario["vulnerability_weight"])
                    covered_high_vuln_risk += weighted
                scenario_score += weighted
        if total_high_vuln_risk > tol:
            equity_rate = covered_high_vuln_risk / total_high_vuln_risk
            if equity_rate + tol < float(cfg["equity_min_coverage_rate"]):
                errors.append(f"{scenario_id} misses high-vulnerability coverage floor")
        else:
            equity_rate = 1.0
        if scenario["facility_alert"] == "1" and not facility_reached:
            errors.append(f"{scenario_id} misses composite reach to a priority-facility tract")
        expected_coverage += float(scenario["probability"]) * scenario_score
        robust_floor = scenario_score if robust_floor is None else min(robust_floor, scenario_score)
        scenario_details[scenario_id] = {
            "covered_risk_points": scenario_score,
            "covered_tracts": covered_tracts,
            "equity_rate": equity_rate,
            "facility_reached": facility_reached,
        }

    robust_floor = robust_floor or 0.0
    benefit = float(cfg["benefit_scale"]) * (expected_coverage + float(cfg["robust_floor_weight"]) * robust_floor)
    cost = float(cfg["cost_scale"]) * total_budget
    profit = benefit - cost
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "profit": profit,
        "objective": profit,
        "expected_coverage_points": expected_coverage,
        "robust_floor_points": robust_floor,
        "benefit": benefit,
        "total_cost": cost,
        "total_budget_used": total_budget,
        "total_lab_hours": total_lab,
        "total_field_hours": total_field,
        "total_weekly_samples": total_samples,
        "selected_sites": len(selected),
        "composite_sites": composite_count,
        "passive_sites": passive_count,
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

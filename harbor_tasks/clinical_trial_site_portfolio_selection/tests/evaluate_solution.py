#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "clinical_trial_site_portfolio_selection"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["site_id", "tier"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    sites = {row["site_id"]: row for row in read_csv(data_dir / "sites.csv")}
    tiers = {row["tier"]: row for row in read_csv(data_dir / "activation_tiers.csv")}
    cohorts = {row["cohort_id"]: row for row in read_csv(data_dir / "cohorts.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    links = {}
    site_links: dict[str, list[str]] = defaultdict(list)
    for row in read_csv(data_dir / "site_cohort_enrollment.csv"):
        links[row["site_id"], row["cohort_id"]] = row
        site_links[row["site_id"]].append(row["cohort_id"])
    country_caps = {row["country"]: row for row in read_csv(data_dir / "country_caps.csv")}
    region_rules = {row["region"]: row for row in read_csv(data_dir / "region_rules.csv")}
    conflicts = [(row["site_id_1"], row["site_id_2"]) for row in read_csv(data_dir / "site_conflicts.csv")]
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "sites": sites,
        "tiers": tiers,
        "cohorts": cohorts,
        "scenarios": scenarios,
        "links": links,
        "site_links": site_links,
        "country_caps": country_caps,
        "region_rules": region_rules,
        "conflicts": conflicts,
        "config": config,
    }


def tier_allowed(site: dict[str, str], tier: dict[str, str]) -> bool:
    if tier["requires_televisit"] == "1" and site["televisit_ready"] != "1":
        return False
    if tier["requires_cold_chain"] == "1" and site["cold_chain_ready"] != "1":
        return False
    return True


def expected_enrollment(site: dict[str, str], tier: dict[str, str], link: dict[str, str], scenario: dict[str, str], months: float) -> float:
    startup_loss = min(months - 0.5, max(0.0, float(site["startup_days"]) * float(scenario["startup_delay_multiplier"]) / 30.0))
    active_months = max(0.0, months - startup_loss)
    raw = (
        active_months
        * float(link["base_monthly_enrollment"])
        * float(link["screening_yield"])
        * float(link["diversity_factor"])
        * float(tier["enrollment_multiplier"])
        * float(scenario["disease_prevalence_multiplier"])
        / float(scenario["dropout_multiplier"])
        / float(scenario["screen_fail_multiplier"])
    )
    if site["competing_trial_load"] == "1":
        raw *= 0.88
    if site["weekend_screening"] == "1":
        raw *= 1.05
    return raw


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
                site_id = row["site_id"].strip()
                tier_name = row["tier"].strip()
                if site_id not in data["sites"]:
                    errors.append(f"Line {line_no}: unknown site_id {site_id}")
                    continue
                if tier_name not in data["tiers"]:
                    errors.append(f"Line {line_no}: unknown tier {tier_name}")
                    continue
                if site_id in selected:
                    errors.append(f"Line {line_no}: duplicate site {site_id}")
                    continue
                if not tier_allowed(data["sites"][site_id], data["tiers"][tier_name]):
                    errors.append(f"Line {line_no}: tier {tier_name} is not eligible for {site_id}")
                selected[site_id] = tier_name
    except FileNotFoundError:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Solution file not found: {solution_path}"],
            "error_count": 1,
        }

    startup_cost = 0.0
    monthly_cost = 0.0
    coordinator = 0.0
    monitoring = 0.0
    quality_sum = 0.0
    cold_count = 0
    inexperienced_count = 0
    tier_counts = defaultdict(int)
    country_count = defaultdict(int)
    region_count = defaultdict(int)
    region_diverse = defaultdict(int)
    region_monitoring = defaultdict(float)

    for site_id, tier_name in selected.items():
        site = data["sites"][site_id]
        tier = data["tiers"][tier_name]
        startup_cost += float(site["startup_cost"]) * float(tier["startup_multiplier"])
        monthly_cost += float(site["monthly_cost"]) * float(tier["monthly_multiplier"])
        coordinator += float(site["coordinator_fte"])
        monitoring += float(tier["monitoring_hours"])
        quality_sum += float(site["data_quality_score"])
        cold_count += 1 if site["cold_chain_ready"] == "1" else 0
        inexperienced_count += 1 if site["inexperienced_site"] == "1" else 0
        tier_counts[tier_name] += 1
        country_count[site["country"]] += 1
        region_count[site["region"]] += 1
        if float(site["diversity_score"]) >= 0.76:
            region_diverse[site["region"]] += 1
        region_monitoring[site["region"]] += float(tier["monitoring_hours"])

    cfg = data["config"]
    if startup_cost > float(cfg["startup_budget"]) + tol:
        errors.append("startup budget exceeded")
    if monthly_cost > float(cfg["monthly_budget"]) + tol:
        errors.append("monthly budget exceeded")
    if coordinator > float(cfg["coordinator_fte_budget"]) + tol:
        errors.append("coordinator FTE budget exceeded")
    if monitoring > float(cfg["monitoring_hours_budget"]) + tol:
        errors.append("monitoring hours budget exceeded")
    if len(selected) < int(cfg["minimum_sites"]):
        errors.append("too few selected sites")
    if len(selected) > int(cfg["maximum_sites"]):
        errors.append("too many selected sites")
    if selected and quality_sum / len(selected) + tol < float(cfg["minimum_quality_average"]):
        errors.append("average site quality is below minimum")
    if cold_count < int(cfg["minimum_cold_chain_sites"]):
        errors.append("too few cold-chain-ready sites")
    if inexperienced_count > int(cfg["maximum_inexperienced_sites"]):
        errors.append("too many inexperienced sites")
    for tier_name, tier in data["tiers"].items():
        if tier_counts[tier_name] > int(tier["max_sites"]):
            errors.append(f"{tier_name} tier maximum exceeded")
    for country, row in data["country_caps"].items():
        if country_count[country] < int(row["min_sites"]):
            errors.append(f"{country} misses minimum selected sites")
        if country_count[country] > int(row["max_sites"]):
            errors.append(f"{country} exceeds maximum selected sites")
    for region, row in data["region_rules"].items():
        if region_count[region] < int(row["min_sites"]):
            errors.append(f"{region} misses minimum selected sites")
        if region_count[region] > int(row["max_sites"]):
            errors.append(f"{region} exceeds maximum selected sites")
        if region_diverse[region] < int(row["min_diverse_sites"]):
            errors.append(f"{region} misses minimum diverse-site count")
        if region_monitoring[region] > float(row["monitoring_hours_cap"]) + tol:
            errors.append(f"{region} monitoring-hour cap exceeded")
    for a, b in data["conflicts"]:
        if a in selected and b in selected:
            errors.append(f"conflicting sites both selected: {a},{b}")

    months = float(cfg["recruitment_months"])
    expected_value = 0.0
    robust_floor = None
    scenario_details = {}
    for scenario_id, scenario in data["scenarios"].items():
        covered_value = 0.0
        equity_total = 0.0
        equity_covered = 0.0
        covered_cohorts = 0
        for cohort_id, cohort in data["cohorts"].items():
            enrollment = 0.0
            for site_id, tier_name in selected.items():
                link = data["links"].get((site_id, cohort_id))
                if not link:
                    continue
                enrollment += expected_enrollment(data["sites"][site_id], data["tiers"][tier_name], link, scenario, months)
            enrollment = min(enrollment, sum(float(data["sites"][site_id]["max_enrollment"]) for site_id in selected if (site_id, cohort_id) in data["links"]))
            target = float(cohort["target_patients"]) * (0.94 + 0.09 * float(scenario["startup_delay_multiplier"]))
            weighted = float(cohort["enrollment_value"])
            if cohort["demographic"] in {"underrepresented", "rural", "pediatric"}:
                weighted *= 1.12
            if float(cohort["equity_min_rate"]) > 0:
                equity_total += weighted
            if enrollment + tol >= target:
                covered_cohorts += 1
                covered_value += weighted
                if float(cohort["equity_min_rate"]) > 0:
                    equity_covered += weighted
        if equity_total > tol:
            floor = max(float(c["equity_min_rate"]) for c in data["cohorts"].values() if float(c["equity_min_rate"]) > 0)
            equity_rate = equity_covered / equity_total
            if equity_rate + tol < floor:
                errors.append(f"{scenario_id} misses equity cohort coverage floor")
        else:
            equity_rate = 1.0
        expected_value += float(scenario["probability"]) * covered_value
        robust_floor = covered_value if robust_floor is None else min(robust_floor, covered_value)
        scenario_details[scenario_id] = {
            "covered_value": covered_value,
            "covered_cohorts": covered_cohorts,
            "equity_rate": equity_rate,
        }

    robust_floor = robust_floor or 0.0
    benefit = float(cfg["benefit_scale"]) * (expected_value + float(cfg["robust_floor_weight"]) * robust_floor)
    cost = float(cfg["cost_scale"]) * (startup_cost + 8.0 * monthly_cost)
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
        "startup_cost": startup_cost,
        "monthly_cost": monthly_cost,
        "coordinator_fte": coordinator,
        "monitoring_hours": monitoring,
        "selected_sites": len(selected),
        "tier_counts": dict(tier_counts),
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

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, expected_enrollment, load_data, tier_allowed


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("clinical_trial_site_portfolio_selection")

    x = {}
    for site_id, site in data["sites"].items():
        for tier_name, tier in data["tiers"].items():
            if tier_allowed(site, tier):
                x[site_id, tier_name] = model.addVar(vtype="B", name=f"x[{site_id},{tier_name}]")
    cover = {
        (scenario_id, cohort_id): model.addVar(vtype="B", name=f"cover[{scenario_id},{cohort_id}]")
        for scenario_id in data["scenarios"]
        for cohort_id in data["cohorts"]
    }
    robust_floor = model.addVar(lb=0.0, name="robust_floor")

    for site_id in data["sites"]:
        model.addCons(quicksum(var for (s, _), var in x.items() if s == site_id) <= 1, name=f"one_tier[{site_id}]")

    selected = quicksum(x.values())
    startup_cost = quicksum(x[s, t] * float(data["sites"][s]["startup_cost"]) * float(data["tiers"][t]["startup_multiplier"]) for s, t in x)
    monthly_cost = quicksum(x[s, t] * float(data["sites"][s]["monthly_cost"]) * float(data["tiers"][t]["monthly_multiplier"]) for s, t in x)
    coordinator = quicksum(x[s, t] * float(data["sites"][s]["coordinator_fte"]) for s, t in x)
    monitoring = quicksum(x[s, t] * float(data["tiers"][t]["monitoring_hours"]) for s, t in x)
    quality = quicksum(x[s, t] * float(data["sites"][s]["data_quality_score"]) for s, t in x)

    model.addCons(startup_cost <= float(cfg["startup_budget"]), name="startup_budget")
    model.addCons(monthly_cost <= float(cfg["monthly_budget"]), name="monthly_budget")
    model.addCons(coordinator <= float(cfg["coordinator_fte_budget"]), name="fte")
    model.addCons(monitoring <= float(cfg["monitoring_hours_budget"]), name="monitoring")
    model.addCons(selected >= int(cfg["minimum_sites"]), name="min_sites")
    model.addCons(selected <= int(cfg["maximum_sites"]), name="max_sites")
    model.addCons(quality >= float(cfg["minimum_quality_average"]) * selected, name="quality_avg")
    model.addCons(quicksum(x[s, t] for s, t in x if data["sites"][s]["cold_chain_ready"] == "1") >= int(cfg["minimum_cold_chain_sites"]), name="cold_sites")
    model.addCons(quicksum(x[s, t] for s, t in x if data["sites"][s]["inexperienced_site"] == "1") <= int(cfg["maximum_inexperienced_sites"]), name="inexperienced")
    for tier_name, tier in data["tiers"].items():
        model.addCons(quicksum(x[s, t] for s, t in x if t == tier_name) <= int(tier["max_sites"]), name=f"tier_cap[{tier_name}]")

    for country, row in data["country_caps"].items():
        keys = [(s, t) for s, t in x if data["sites"][s]["country"] == country]
        model.addCons(quicksum(x[key] for key in keys) >= int(row["min_sites"]), name=f"country_min[{country}]")
        model.addCons(quicksum(x[key] for key in keys) <= int(row["max_sites"]), name=f"country_max[{country}]")
    for region, row in data["region_rules"].items():
        keys = [(s, t) for s, t in x if data["sites"][s]["region"] == region]
        model.addCons(quicksum(x[key] for key in keys) >= int(row["min_sites"]), name=f"region_min[{region}]")
        model.addCons(quicksum(x[key] for key in keys) <= int(row["max_sites"]), name=f"region_max[{region}]")
        model.addCons(quicksum(x[s, t] for s, t in keys if float(data["sites"][s]["diversity_score"]) >= 0.76) >= int(row["min_diverse_sites"]), name=f"region_diverse[{region}]")
        model.addCons(quicksum(x[s, t] * float(data["tiers"][t]["monitoring_hours"]) for s, t in keys) <= float(row["monitoring_hours_cap"]), name=f"region_monitor[{region}]")
    for a, b in data["conflicts"]:
        model.addCons(quicksum(x[s, t] for s, t in x if s in {a, b}) <= 1, name=f"conflict[{a},{b}]")

    expected_value = 0
    months = float(cfg["recruitment_months"])
    for scenario_id, scenario in data["scenarios"].items():
        scenario_terms = []
        equity_terms = []
        equity_total = 0.0
        for cohort_id, cohort in data["cohorts"].items():
            weighted = float(cohort["enrollment_value"]) * (1.12 if cohort["demographic"] in {"underrepresented", "rural", "pediatric"} else 1.0)
            scenario_terms.append(weighted * cover[scenario_id, cohort_id])
            if float(cohort["equity_min_rate"]) > 0:
                equity_total += weighted
                equity_terms.append(weighted * cover[scenario_id, cohort_id])
            enrollment_terms = []
            for site_id in data["sites"]:
                link = data["links"].get((site_id, cohort_id))
                if not link:
                    continue
                for tier_name in data["tiers"]:
                    key = (site_id, tier_name)
                    if key not in x:
                        continue
                    enrollment_terms.append(x[key] * expected_enrollment(data["sites"][site_id], data["tiers"][tier_name], link, scenario, months))
            target = float(cohort["target_patients"]) * (0.94 + 0.09 * float(scenario["startup_delay_multiplier"]))
            model.addCons(quicksum(enrollment_terms) >= target * cover[scenario_id, cohort_id], name=f"cover[{scenario_id},{cohort_id}]")
        floor = max(float(c["equity_min_rate"]) for c in data["cohorts"].values() if float(c["equity_min_rate"]) > 0)
        model.addCons(quicksum(equity_terms) >= floor * equity_total, name=f"equity[{scenario_id}]")
        scenario_value = quicksum(scenario_terms)
        model.addCons(robust_floor <= scenario_value, name=f"robust[{scenario_id}]")
        expected_value += float(scenario["probability"]) * scenario_value

    benefit = float(cfg["benefit_scale"]) * (expected_value + float(cfg["robust_floor_weight"]) * robust_floor)
    cost = float(cfg["cost_scale"]) * (startup_cost + 8.0 * monthly_cost)
    model.setObjective(benefit - cost, "maximize")
    return model, data, x


def write_solution(path: Path, model: Model, x: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["site_id", "tier"])
        writer.writeheader()
        for site_id, tier in sorted(x):
            if model.getVal(x[site_id, tier]) > 0.5:
                writer.writerow({"site_id": site_id, "tier": tier})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/clinical_trial_site_portfolio_selection_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, data, x = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    model.setParam("presolving/maxrounds", 5)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, x)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(json.dumps({
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "mip_gap": model.getGap(),
        "solution": str(args.output),
        "evaluation_objective": evaluation["objective"],
        "selected_sites": evaluation["selected_sites"],
        "expected_covered_value": evaluation["expected_covered_value"],
        "robust_floor_value": evaluation["robust_floor_value"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

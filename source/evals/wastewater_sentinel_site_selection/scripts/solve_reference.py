#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data, sampler_allowed


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("wastewater_sentinel_site_selection")

    x = {}
    samples = {}
    for site_id, site in data["sites"].items():
        for sampler in data["samplers"]:
            if sampler_allowed(site, sampler):
                x[site_id, sampler] = model.addVar(vtype="B", name=f"x[{site_id},{sampler}]")
                samples[site_id, sampler] = model.addVar(
                    vtype="I",
                    lb=0,
                    ub=int(site["max_weekly_samples"]),
                    name=f"samples[{site_id},{sampler}]",
                )
    cover = {
        (scenario_id, tract_id): model.addVar(vtype="B", name=f"cover[{scenario_id},{tract_id}]")
        for scenario_id in data["scenarios"]
        for tract_id in data["tracts"]
    }
    robust_floor = model.addVar(lb=0.0, name="robust_floor")

    for site_id, site in data["sites"].items():
        site_choices = [x[site_id, m] for (s, m) in x if s == site_id]
        model.addCons(quicksum(site_choices) <= 1, name=f"one_method[{site_id}]")
        for sampler in data["samplers"]:
            key = (site_id, sampler)
            if key not in x:
                continue
            model.addCons(samples[key] <= int(site["max_weekly_samples"]) * x[key], name=f"max_samples[{site_id},{sampler}]")
            model.addCons(samples[key] >= int(site["min_weekly_samples"]) * x[key], name=f"min_samples[{site_id},{sampler}]")

    selected_expr = quicksum(x.values())
    model.addCons(selected_expr >= int(cfg["minimum_sites"]), name="minimum_sites")
    model.addCons(selected_expr <= int(cfg["maximum_sites"]), name="maximum_sites")
    total_budget = quicksum(
        x[site_id, sampler] * (float(data["sites"][site_id]["setup_cost"]) + float(data["samplers"][sampler]["deploy_cost"]))
        + samples[site_id, sampler] * float(data["samplers"][sampler]["per_sample_cost"])
        for site_id, sampler in x
    )
    total_lab = quicksum(samples[site_id, sampler] * float(data["samplers"][sampler]["lab_hours_per_sample"]) for site_id, sampler in x)
    total_field = quicksum(
        x[site_id, sampler] * float(data["sites"][site_id]["field_base_hours"])
        + samples[site_id, sampler] * float(data["samplers"][sampler]["field_hours_per_sample"])
        for site_id, sampler in x
    )
    total_samples = quicksum(samples.values())
    model.addCons(total_budget <= float(cfg["total_budget"]), name="budget")
    model.addCons(total_lab <= float(cfg["weekly_lab_hours"]), name="lab")
    model.addCons(total_field <= float(cfg["weekly_field_hours"]), name="field")
    model.addCons(total_samples <= int(cfg["total_weekly_samples"]), name="samples")
    model.addCons(quicksum(x[key] for key in x if key[1] == "composite") <= int(cfg["composite_site_limit"]), name="composite_limit")
    model.addCons(quicksum(x[key] for key in x if key[1] == "passive") <= int(cfg["passive_site_limit"]), name="passive_limit")

    for district, row in data["district_caps"].items():
        district_keys = [(s, m) for (s, m) in x if data["sites"][s]["district"] == district]
        model.addCons(
            quicksum(
                x[s, m] * float(data["sites"][s]["field_base_hours"])
                + samples[s, m] * float(data["samplers"][m]["field_hours_per_sample"])
                for s, m in district_keys
            )
            <= float(row["field_hours_cap"]),
            name=f"district_hours[{district}]",
        )
        model.addCons(quicksum(x[s, m] for s, m in district_keys) <= int(row["max_sites"]), name=f"district_sites[{district}]")

    trunk_to_keys = defaultdict(list)
    for key in x:
        trunk_to_keys[data["sites"][key[0]]["trunk_group"]].append(key)
    for trunk, keys in trunk_to_keys.items():
        model.addCons(quicksum(x[key] for key in keys) <= data["trunk_caps"][trunk], name=f"trunk[{trunk}]")
    for a, b in data["conflicts"]:
        a_keys = [key for key in x if key[0] == a]
        b_keys = [key for key in x if key[0] == b]
        model.addCons(quicksum(x[key] for key in a_keys + b_keys) <= 1, name=f"conflict[{a},{b}]")

    expected_coverage = 0
    for scenario_id, scenario in data["scenarios"].items():
        scenario_score_terms = []
        high_total = 0.0
        high_terms = []
        facility_terms = []
        for tract_id, tract in data["tracts"].items():
            risk_row = data["risk"][scenario_id, tract_id]
            risk_points = float(risk_row["risk_points"])
            weighted_risk = risk_points * (float(scenario["vulnerability_weight"]) if tract["high_vulnerability"] == "1" else 1.0)
            scenario_score_terms.append(weighted_risk * cover[scenario_id, tract_id])
            if tract["high_vulnerability"] == "1":
                high_total += weighted_risk
                high_terms.append(weighted_risk * cover[scenario_id, tract_id])
            signal_terms = []
            for site_id in data["site_tracts"]:
                link = data["coverage"].get((site_id, tract_id))
                if not link:
                    continue
                for sampler in data["samplers"]:
                    key = (site_id, sampler)
                    if key not in samples:
                        continue
                    signal_terms.append(
                        samples[key]
                        * float(link["coverage_fraction"])
                        * float(data["samplers"][sampler]["detection_multiplier"])
                        * float(scenario["signal_multiplier"])
                        * float(scenario["decay_multiplier"])
                        / float(link["dilution_factor"])
                    )
                    if sampler == "composite" and link["facility_reach"] == "1":
                        facility_terms.append(x[key])
            model.addCons(quicksum(signal_terms) >= float(risk_row["detection_threshold"]) * cover[scenario_id, tract_id], name=f"signal[{scenario_id},{tract_id}]")
        scenario_score = quicksum(scenario_score_terms)
        model.addCons(robust_floor <= scenario_score, name=f"robust[{scenario_id}]")
        if high_total > 0:
            model.addCons(quicksum(high_terms) >= float(cfg["equity_min_coverage_rate"]) * high_total, name=f"equity[{scenario_id}]")
        if scenario["facility_alert"] == "1":
            model.addCons(quicksum(facility_terms) >= 1, name=f"facility[{scenario_id}]")
        expected_coverage += float(scenario["probability"]) * scenario_score

    benefit = float(cfg["benefit_scale"]) * (expected_coverage + float(cfg["robust_floor_weight"]) * robust_floor)
    objective = benefit - float(cfg["cost_scale"]) * total_budget
    model.setObjective(objective, "maximize")
    return model, data, x, samples


def write_solution(path: Path, model: Model, data: dict, x: dict, samples: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["site_id", "sampler", "weekly_samples"])
        writer.writeheader()
        for site_id, sampler in sorted(x):
            if model.getVal(x[site_id, sampler]) > 0.5:
                writer.writerow({
                    "site_id": site_id,
                    "sampler": sampler,
                    "weekly_samples": int(round(model.getVal(samples[site_id, sampler]))),
                })


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/wastewater_sentinel_site_selection_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, data, x, samples = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    model.setParam("presolving/maxrounds", 5)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, data, x, samples)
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
        "total_weekly_samples": evaluation["total_weekly_samples"],
        "expected_coverage_points": evaluation["expected_coverage_points"],
        "robust_floor_points": evaluation["robust_floor_points"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

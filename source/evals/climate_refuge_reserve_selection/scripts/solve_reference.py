#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, action_allowed, evaluate, load_data, scenario_factor


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("climate_refuge_reserve_selection")

    x = {}
    for parcel_id, parcel in data["parcels"].items():
        for action in data["actions"]:
            if action_allowed(parcel, action):
                x[parcel_id, action] = model.addVar(vtype="B", name=f"x[{parcel_id},{action}]")
    cover = {
        (scenario_id, feature_id): model.addVar(vtype="B", name=f"cover[{scenario_id},{feature_id}]")
        for scenario_id in data["scenarios"]
        for feature_id in data["features"]
    }
    robust_floor = model.addVar(lb=0.0, name="robust_floor")

    for parcel_id in data["parcels"]:
        model.addCons(quicksum(var for (p, _), var in x.items() if p == parcel_id) <= 1, name=f"one_action[{parcel_id}]")

    selected = quicksum(x.values())
    model.addCons(selected >= int(cfg["minimum_selected_parcels"]), name="min_selected")
    model.addCons(selected <= int(cfg["maximum_selected_parcels"]), name="max_selected")

    capital = quicksum(
        x[p, a] * float(data["parcels"][p]["acquisition_cost"]) * float(data["actions"][a]["fixed_cost_multiplier"])
        for p, a in x
    )
    maintenance = quicksum(
        x[p, a] * float(data["parcels"][p]["annual_maintenance_cost"]) * float(data["actions"][a]["maintenance_multiplier"])
        for p, a in x
    )
    staff = quicksum(
        x[p, a] * float(data["parcels"][p]["staff_days"]) * float(data["actions"][a]["staff_multiplier"])
        for p, a in x
    )
    nursery = quicksum(x[p, a] * float(data["actions"][a]["nursery_units"]) for p, a in x)
    model.addCons(capital <= float(cfg["capital_budget"]), name="capital")
    model.addCons(maintenance <= float(cfg["annual_maintenance_budget"]), name="maintenance")
    model.addCons(staff <= float(cfg["staff_day_budget"]), name="staff")
    model.addCons(nursery <= float(cfg["nursery_unit_budget"]), name="nursery")
    model.addCons(
        quicksum(x[p, a] for p, a in x if data["parcels"][p]["migration_corridor"] == "1")
        >= int(cfg["minimum_migration_corridors"]),
        name="migration_corridors",
    )
    model.addCons(
        quicksum(x[p, a] for p, a in x if a == "protect") >= int(cfg["minimum_protect_actions"]),
        name="min_protect_actions",
    )
    model.addCons(
        quicksum(x[p, a] for p, a in x if a == "migration_easement") >= int(cfg["minimum_migration_easement_actions"]),
        name="min_migration_easements",
    )
    model.addCons(
        quicksum(x[p, a] for p, a in x if a == "restore") <= int(cfg["maximum_restore_actions"]),
        name="max_restore_actions",
    )

    for region, row in data["regions"].items():
        keys = [(p, a) for p, a in x if data["parcels"][p]["region"] == region]
        model.addCons(quicksum(x[key] for key in keys) >= int(row["min_selected"]), name=f"region_min[{region}]")
        model.addCons(quicksum(x[key] for key in keys) <= int(row["max_selected"]), name=f"region_max[{region}]")
        model.addCons(
            quicksum(x[p, a] for p, a in keys if data["parcels"][p]["public_access"] == "1")
            >= int(row["min_public_access"]),
            name=f"region_access[{region}]",
        )
        model.addCons(
            quicksum(x[p, a] * float(data["parcels"][p]["staff_days"]) * float(data["actions"][a]["staff_multiplier"]) for p, a in keys)
            <= float(row["staff_day_cap"]),
            name=f"region_staff[{region}]",
        )
    for a, b in data["conflicts"]:
        keys = [(p, act) for p, act in x if p in {a, b}]
        model.addCons(quicksum(x[key] for key in keys) <= 1, name=f"conflict[{a},{b}]")

    expected_value = 0
    max_feature_value_sum = 0
    for scenario_id, scenario in data["scenarios"].items():
        scenario_terms = []
        priority_terms = []
        priority_total = 0.0
        for feature_id, feature in data["features"].items():
            feature_value = float(feature["conservation_value"]) * float(feature["vulnerability_weight"])
            scenario_terms.append(feature_value * cover[scenario_id, feature_id])
            if float(feature["priority_min_rate"]) > 0:
                priority_total += feature_value
                priority_terms.append(feature_value * cover[scenario_id, feature_id])
            contribution_terms = []
            for parcel_id in data["parcels"]:
                link = data["links"].get((parcel_id, feature_id))
                if not link:
                    continue
                for action_name in data["actions"]:
                    key = (parcel_id, action_name)
                    if key not in x:
                        continue
                    contribution_terms.append(
                        x[key]
                        * float(link["base_habitat_units"])
                        * float(link["connectivity_factor"])
                        * scenario_factor(data["parcels"][parcel_id], data["actions"][action_name], scenario, feature)
                    )
            target = float(feature["base_target_units"]) * (0.92 + 0.10 * float(scenario["sea_level_stress"]))
            model.addCons(quicksum(contribution_terms) >= target * cover[scenario_id, feature_id], name=f"feature[{scenario_id},{feature_id}]")
        floor = max(float(f["priority_min_rate"]) for f in data["features"].values() if float(f["priority_min_rate"]) > 0)
        model.addCons(quicksum(priority_terms) >= floor * priority_total, name=f"priority[{scenario_id}]")
        scenario_value = quicksum(scenario_terms)
        model.addCons(robust_floor <= scenario_value, name=f"robust[{scenario_id}]")
        expected_value += float(scenario["probability"]) * scenario_value
        max_feature_value_sum = max(max_feature_value_sum, sum(float(f["conservation_value"]) * float(f["vulnerability_weight"]) for f in data["features"].values()))

    benefit = float(cfg["benefit_scale"]) * (expected_value + float(cfg["robust_floor_weight"]) * robust_floor)
    cost = float(cfg["cost_scale"]) * (capital + 3.0 * maintenance)
    model.setObjective(benefit - cost, "maximize")
    return model, data, x


def write_solution(path: Path, model: Model, x: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["parcel_id", "action"])
        writer.writeheader()
        for parcel_id, action in sorted(x):
            if model.getVal(x[parcel_id, action]) > 0.5:
                writer.writerow({"parcel_id": parcel_id, "action": action})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/climate_refuge_reserve_selection_solution.csv"), type=Path)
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
        "selected_parcels": evaluation["selected_parcels"],
        "expected_covered_value": evaluation["expected_covered_value"],
        "robust_floor_value": evaluation["robust_floor_value"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

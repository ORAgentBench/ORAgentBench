#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("coastal_aquaculture_feed_oxygen_planning")
    feed = {
        (c, d, f): model.addVar(lb=0, name=f"feed[{c},{d},{f}]")
        for c in data["cages"]
        for d in data["days"]
        for f in data["feeds"]
    }
    aeration = {
        (c, d): model.addVar(lb=0, name=f"aeration[{c},{d}]")
        for c in data["cages"]
        for d in data["days"]
    }

    for cage_id, cage in data["cages"].items():
        for day, day_row in data["days"].items():
            cond = data["conditions"][cage_id, day]
            total_feed = quicksum(feed[cage_id, day, f] for f in data["feeds"])
            model.addCons(total_feed >= float(cage["min_feed_kg"]) * float(cond["appetite_factor"]))
            model.addCons(total_feed <= float(cage["max_feed_kg"]) * float(cond["appetite_factor"]))
            model.addCons(
                quicksum(feed[cage_id, day, f] * float(data["feeds"][f]["protein_fraction"]) for f in data["feeds"])
                >= float(cage["min_protein_fraction"]) * total_feed
            )
            oxygen_load = quicksum(
                feed[cage_id, day, f] * float(data["feeds"][f]["oxygen_load_per_kg"]) for f in data["feeds"]
            )
            model.addCons(
                float(day_row["baseline_oxygen_mg_l"])
                + aeration[cage_id, day] * float(cfg["aeration_oxygen_gain_per_hour"])
                - float(cond["oxygen_sensitivity"]) * float(cage["biomass_tonnes"])
                - 0.0012 * oxygen_load
                >= float(cage["min_oxygen_mg_l"])
            )

    for day, day_row in data["days"].items():
        model.addCons(
            quicksum(feed[c, day, f] for c in data["cages"] for f in data["feeds"])
            <= float(day_row["feed_barge_capacity_kg"])
        )
        model.addCons(
            quicksum(aeration[c, day] for c in data["cages"]) <= float(day_row["aerator_hour_limit"])
        )
        model.addCons(
            quicksum(
                feed[c, day, f] * float(data["feeds"][f]["fishmeal_share"])
                for c in data["cages"]
                for f in data["feeds"]
            )
            <= float(day_row["max_fishmeal_kg"])
        )

    objective = quicksum(
        feed[c, d, f] * float(data["feeds"][f]["cost_per_kg"])
        for c in data["cages"]
        for d in data["days"]
        for f in data["feeds"]
    )
    objective += quicksum(
        aeration[c, d]
        * (float(cfg["aeration_fixed_cost_per_hour"]) + float(data["days"][d]["power_cost_per_hour"]) * 42.0)
        for c in data["cages"]
        for d in data["days"]
    )
    model.setObjective(objective, "minimize")
    return model, feed, aeration


def write_solution(path: Path, model: Model, feed: dict, aeration: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "cage_id", "day", "feed_id", "value"])
        writer.writeheader()
        for (cage_id, day, feed_id), var in sorted(feed.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow(
                    {"row_type": "feed", "cage_id": cage_id, "day": day, "feed_id": feed_id, "value": f"{value:.10f}"}
                )
        for (cage_id, day), var in sorted(aeration.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow(
                    {"row_type": "aeration", "cage_id": cage_id, "day": day, "feed_id": "", "value": f"{value:.10f}"}
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/coastal_aquaculture_feed_oxygen_planning_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, feed, aeration = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, feed, aeration)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(
        json.dumps(
            {
                "status": str(model.getStatus()),
                "objective": model.getObjVal(),
                "best_bound": model.getDualbound(),
                "mip_gap": model.getGap(),
                "solution": str(args.output),
                "evaluation_objective": evaluation["objective"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data, zone_value


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    cfg = data["config"]
    model = Model("private_5g_small_cell_planning")
    build = {site_id: model.addVar(vtype="B", name=f"build[{site_id}]") for site_id in data["sites"]}
    cover = {
        key: model.addVar(vtype="B", name=f"cover[{key[0]},{key[1]}]")
        for key in data["coverage"]
    }

    model.addCons(
        quicksum(float(row["build_cost_kusd"]) * build[site_id] for site_id, row in data["sites"].items())
        <= float(cfg["budget_kusd"])
    )
    model.addCons(
        quicksum(build[site_id] for site_id, row in data["sites"].items() if int(row["fiber_ready"]))
        >= float(cfg["min_fiber_ready_sites"])
    )
    for zone_id in data["zones"]:
        model.addCons(
            quicksum(cover[site_id, zone_id] for site_id in data["sites"] if (site_id, zone_id) in cover) <= 1
        )
    for site_id, row in data["sites"].items():
        model.addCons(
            quicksum(cover[site_id, zone_id] for zone_id in data["zones"] if (site_id, zone_id) in cover)
            <= float(row["max_zone_assignments"]) * build[site_id]
        )
        model.addCons(
            quicksum(
                float(data["coverage"][site_id, zone_id]["demand_mbps"]) * cover[site_id, zone_id]
                for zone_id in data["zones"]
                if (site_id, zone_id) in cover
            )
            <= float(row["capacity_mbps"]) * build[site_id]
        )
    total_critical = sum(
        float(row["residents"]) for row in data["zones"].values() if int(row["critical_facility"])
    )
    model.addCons(
        quicksum(
            float(data["zones"][zone_id]["residents"]) * cover[site_id, zone_id]
            for (site_id, zone_id) in cover
            if int(data["zones"][zone_id]["critical_facility"])
        )
        >= float(cfg["critical_coverage_floor"]) * total_critical
    )

    objective = quicksum(
        zone_value(data["zones"][zone_id], data["coverage"][site_id, zone_id]) * variable
        for (site_id, zone_id), variable in cover.items()
    )
    objective -= quicksum(
        float(row["annual_opex_kusd"]) * float(cfg["opex_penalty_weight"]) * build[site_id]
        for site_id, row in data["sites"].items()
    )
    model.setObjective(objective, "maximize")
    return model, build, cover


def write_solution(path: Path, model: Model, build: dict, cover: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "site_id", "zone_id", "value"])
        writer.writeheader()
        for site_id, variable in sorted(build.items()):
            if model.getVal(variable) > 0.5:
                writer.writerow({"row_type": "build", "site_id": site_id, "zone_id": "", "value": "1"})
        for (site_id, zone_id), variable in sorted(cover.items()):
            if model.getVal(variable) > 0.5:
                writer.writerow({"row_type": "cover", "site_id": site_id, "zone_id": zone_id, "value": "1"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/private_5g_small_cell_planning_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, build, cover = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, build, cover)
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
                "evaluation_profit": evaluation["profit"],
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

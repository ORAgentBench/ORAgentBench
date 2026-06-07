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
    durable_years = float(data["config"]["durable_year_threshold"])
    model = Model("carbon_removal_credit_portfolio")
    contract = {p: model.addVar(vtype="B", name=f"contract[{p}]") for p in data["projects"]}
    alloc = {
        (b, p): model.addVar(lb=0, name=f"alloc[{b},{p}]")
        for (b, p) in data["elig"]
    }

    for project_id, project in data["projects"].items():
        total = quicksum(alloc[b, project_id] for b in data["buyers"] if (b, project_id) in alloc)
        model.addCons(total <= float(project["available_tonnes"]) * contract[project_id])
        model.addCons(total >= float(project["min_contract_tonnes"]) * contract[project_id])

    for buyer_id, buyer in data["buyers"].items():
        target = float(buyer["target_tonnes"])
        buyer_alloc = quicksum(alloc[buyer_id, p] for p in data["projects"] if (buyer_id, p) in alloc)
        model.addCons(buyer_alloc == target)
        model.addCons(
            quicksum(
                alloc[buyer_id, p] * float(data["projects"][p]["price_per_tonne"]) / 1000.0
                for p in data["projects"]
                if (buyer_id, p) in alloc
            )
            <= float(buyer["budget_kusd"])
        )
        model.addCons(
            quicksum(
                alloc[buyer_id, p]
                for p, project in data["projects"].items()
                if (buyer_id, p) in alloc and float(project["permanence_years"]) >= durable_years
            )
            >= float(buyer["min_durable_share"]) * target
        )
        model.addCons(
            quicksum(
                alloc[buyer_id, p]
                for p, project in data["projects"].items()
                if (buyer_id, p) in alloc and project["region"] == buyer["home_region"]
            )
            >= float(buyer["min_home_region_share"]) * target
        )
        for project_id in data["projects"]:
            if (buyer_id, project_id) in alloc:
                model.addCons(alloc[buyer_id, project_id] <= float(buyer["max_single_project_share"]) * target)
                model.addCons(alloc[buyer_id, project_id] <= float(data["elig"][buyer_id, project_id]["max_tonnes"]))

    objective = quicksum(
        float(project["fixed_onboarding_kusd"]) * contract[project_id]
        for project_id, project in data["projects"].items()
    )
    objective += quicksum(
        alloc[buyer_id, project_id]
        * (float(data["projects"][project_id]["price_per_tonne"]) - float(data["elig"][buyer_id, project_id]["preference_bonus_per_tonne"]))
        / 1000.0
        for (buyer_id, project_id) in alloc
    )
    model.setObjective(objective, "minimize")
    return model, contract, alloc


def write_solution(path: Path, model: Model, contract: dict, alloc: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "buyer_id", "project_id", "value"])
        writer.writeheader()
        for project_id, var in sorted(contract.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"row_type": "contract", "buyer_id": "", "project_id": project_id, "value": "1"})
        for (buyer_id, project_id), var in sorted(alloc.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow(
                    {
                        "row_type": "allocate",
                        "buyer_id": buyer_id,
                        "project_id": project_id,
                        "value": f"{value:.10f}",
                    }
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/carbon_removal_credit_portfolio_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, contract, alloc = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, contract, alloc)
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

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
    model = Model("front_distribution_center_robust_inventory")

    cases = {}
    for sku, row in data["skus"].items():
        pack = int(row["case_pack"])
        lb = int(float(row["min_units"]) // pack)
        if lb * pack < float(row["min_units"]):
            lb += 1
        ub = int(float(row["max_units"]) // pack)
        cases[sku] = model.addVar(vtype="I", lb=lb, ub=ub, name=f"cases[{sku}]")

    fulfill = {}
    for (scen, order), demand in data["demand"].items():
        fulfill[scen, order] = model.addVar(vtype="I", lb=0, ub=demand, name=f"fulfill[{scen},{order}]")

    worst_shortfall = model.addVar(lb=0, name="worst_priority_shortfall")
    stock_units = {
        sku: int(row["case_pack"]) * cases[sku]
        for sku, row in data["skus"].items()
    }

    model.addCons(
        quicksum(stock_units[sku] * float(row["unit_volume"]) for sku, row in data["skus"].items())
        <= float(data["config"]["total_capacity_volume"])
    )
    for storage_class, capacity in data["storage"].items():
        model.addCons(
            quicksum(
                stock_units[sku] * float(row["unit_volume"])
                for sku, row in data["skus"].items()
                if row["storage_class"] == storage_class
            )
            <= capacity
        )
    model.addCons(
        quicksum(cases[sku] * float(row["fragile_pick_face"]) for sku, row in data["skus"].items())
        <= float(data["config"]["fragile_pick_face_capacity"])
    )

    for scen in data["scenarios"]:
        priority_shortfall_terms = []
        for sku in data["skus"]:
            model.addCons(
                quicksum(
                    units * fulfill[scen, order]
                    for order, comp in data["composition"].items()
                    for comp_sku, units in comp.items()
                    if comp_sku == sku and (scen, order) in fulfill
                )
                <= stock_units[sku]
            )
        for order, order_row in data["orders"].items():
            demand = data["demand"].get((scen, order), 0)
            if demand <= 0:
                continue
            min_fill_rate = float(order_row["min_fill_rate"])
            if min_fill_rate > 0:
                model.addCons(fulfill[scen, order] >= min_fill_rate * demand)
            priority_shortfall_terms.append((demand - fulfill[scen, order]) * float(order_row["priority_weight"]))
        model.addCons(worst_shortfall >= quicksum(priority_shortfall_terms))

    expected_contribution = quicksum(
        float(data["scenarios"][scen]["probability"])
        * (
            quicksum(
                fulfill[scen, order] * float(data["orders"][order]["basket_margin"])
                - (demand - fulfill[scen, order]) * float(data["orders"][order]["lost_sale_penalty"])
                for (s2, order), demand in data["demand"].items()
                if s2 == scen
            )
        )
        for scen in data["scenarios"]
    )
    holding_cost = quicksum(stock_units[sku] * float(row["holding_cost"]) for sku, row in data["skus"].items())
    objective = expected_contribution - holding_cost - float(data["config"]["priority_tail_penalty"]) * worst_shortfall
    model.setObjective(objective, "maximize")
    return model, cases, fulfill


def write_solution(path: Path, model: Model, cases: dict, fulfill: dict, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "sku_id", "scenario_id", "order_type_id", "value"])
        writer.writeheader()
        for sku, var in sorted(cases.items()):
            qty = round(model.getVal(var)) * int(data["skus"][sku]["case_pack"])
            writer.writerow({"row_type": "stock", "sku_id": sku, "scenario_id": "", "order_type_id": "", "value": int(qty)})
        for (scen, order), var in sorted(fulfill.items()):
            qty = round(model.getVal(var))
            if qty > 0:
                writer.writerow({"row_type": "fulfill", "sku_id": "", "scenario_id": scen, "order_type_id": order, "value": int(qty)})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/front_distribution_center_robust_inventory_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    data = load_data(args.env_dir)
    model, cases, fulfill = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")

    write_solution(args.output, model, cases, fulfill, data)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(json.dumps({
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "mip_gap": model.getGap(),
        "solution": str(args.output),
        "evaluation_profit": evaluation["profit"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

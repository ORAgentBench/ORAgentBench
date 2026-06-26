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
    model = Model("second_life_battery_pack_assembly")
    setup = {
        (line_id, family): model.addVar(vtype="B", name=f"setup[{line_id},{family}]")
        for (line_id, family) in data["line_family"]
    }
    build = {
        (line_id, order_id, lot_id): model.addVar(vtype="I", lb=0, name=f"build[{line_id},{order_id},{lot_id}]")
        for line_id in data["lines"]
        for (order_id, lot_id) in data["compat"]
        if (line_id, data["orders"][order_id]["pack_family"]) in data["line_family"]
    }

    for (line_id, order_id, lot_id), var in build.items():
        family = data["orders"][order_id]["pack_family"]
        model.addCons(var <= float(data["compat"][order_id, lot_id]["max_packs"]) * setup[line_id, family])

    for line_id, line in data["lines"].items():
        hours = quicksum(
            float(row["setup_hours"]) * setup[line_id, family]
            for (lid, family), row in data["line_family"].items()
            if lid == line_id
        )
        hours += quicksum(
            var
            * float(data["line_family"][line_id, data["orders"][order_id]["pack_family"]]["base_hours_per_pack"])
            * float(data["compat"][order_id, lot_id]["hours_multiplier"])
            for (lid, order_id, lot_id), var in build.items()
            if lid == line_id
        )
        model.addCons(hours <= float(line["available_hours"]))

    for lot_id, lot in data["lots"].items():
        model.addCons(
            quicksum(
                var * float(data["orders"][order_id]["cells_per_pack"])
                for (line_id, order_id, lid), var in build.items()
                if lid == lot_id
            )
            <= float(lot["available_cells"])
        )

    for order_id, order in data["orders"].items():
        packs = quicksum(var for (line_id, oid, lot_id), var in build.items() if oid == order_id)
        model.addCons(packs <= float(order["requested_packs"]))
        model.addCons(packs >= float(order["minimum_fill_rate"]) * float(order["requested_packs"]))
        model.addCons(
            quicksum(
                var * float(data["lots"][lot_id]["state_of_health"])
                for (line_id, oid, lot_id), var in build.items()
                if oid == order_id
            )
            >= float(order["min_avg_soh"]) * packs
        )
        model.addCons(
            quicksum(
                var * float(data["lots"][lot_id]["safety_score"])
                for (line_id, oid, lot_id), var in build.items()
                if oid == order_id
            )
            >= float(order["min_avg_safety_score"]) * packs
        )

    objective = quicksum(
        var * float(data["orders"][order_id]["revenue_per_pack"])
        for (line_id, order_id, lot_id), var in build.items()
    )
    objective -= quicksum(
        var * float(data["orders"][order_id]["cells_per_pack"]) * float(data["lots"][lot_id]["cell_cost"])
        for (line_id, order_id, lot_id), var in build.items()
    )
    objective -= quicksum(
        var
        * float(data["line_family"][line_id, data["orders"][order_id]["pack_family"]]["base_hours_per_pack"])
        * float(data["compat"][order_id, lot_id]["hours_multiplier"])
        * float(data["lines"][line_id]["variable_cost_per_hour"])
        for (line_id, order_id, lot_id), var in build.items()
    )
    objective -= quicksum(
        var
        * (
            float(data["compat"][order_id, lot_id]["test_cost_per_pack"])
            + float(data["config"].get("warranty_risk_cost_scale", 35.0))
            * float(data["lots"][lot_id]["warranty_factor"])
        )
        for (line_id, order_id, lot_id), var in build.items()
    )
    objective -= quicksum(
        float(row["setup_cost"]) * setup[line_id, family]
        for (line_id, family), row in data["line_family"].items()
    )
    model.setObjective(objective, "maximize")
    return model, setup, build


def write_solution(path: Path, model: Model, setup: dict, build: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "line_id", "order_id", "lot_id", "value"])
        writer.writeheader()
        for (line_id, family), var in sorted(setup.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"row_type": "setup", "line_id": line_id, "order_id": family, "lot_id": "", "value": "1"})
        for (line_id, order_id, lot_id), var in sorted(build.items()):
            value = round(model.getVal(var))
            if value > 0:
                writer.writerow(
                    {
                        "row_type": "build",
                        "line_id": line_id,
                        "order_id": order_id,
                        "lot_id": lot_id,
                        "value": str(value),
                    }
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/second_life_battery_pack_assembly_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, setup, build = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, setup, build)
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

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
    model = Model("additive_microfactory_order_planning")
    setup = {
        key: model.addVar(vtype="B", name=f"setup[{key[0]},{key[1]}]")
        for key in data["elig"]
    }
    produce = {
        (printer_id, order["material_id"], order_id): model.addVar(
            vtype="I", lb=0, ub=float(order["requested_parts"]), name=f"produce[{printer_id},{order_id}]"
        )
        for order_id, order in data["orders"].items()
        for printer_id in data["printers"]
        if (printer_id, order["material_id"]) in data["elig"]
    }

    for (printer_id, material_id, order_id), variable in produce.items():
        model.addCons(variable <= float(data["orders"][order_id]["requested_parts"]) * setup[printer_id, material_id])

    for order_id, order in data["orders"].items():
        produced = quicksum(
            variable for (printer_id, material_id, oid), variable in produce.items() if oid == order_id
        )
        model.addCons(produced <= float(order["requested_parts"]))
        model.addCons(produced >= float(order["minimum_fill_rate"]) * float(order["requested_parts"]))
        if int(order["regulated"]):
            for (printer_id, material_id, oid), variable in produce.items():
                if oid == order_id and not int(data["printers"][printer_id]["medical_certified"]):
                    model.addCons(variable == 0)

    for printer_id, printer in data["printers"].items():
        hours = quicksum(
            float(data["elig"][printer_id, material_id]["setup_hours"]) * setup[printer_id, material_id]
            for material_id in data["materials"]
            if (printer_id, material_id) in setup
        )
        hours += quicksum(
            variable
            * float(data["orders"][order_id]["print_hours_per_part"])
            / float(data["elig"][printer_id, material_id]["speed_multiplier"])
            for (pid, material_id, order_id), variable in produce.items()
            if pid == printer_id
        )
        model.addCons(hours <= float(printer["available_hours"]))

    for material_id, material in data["materials"].items():
        used = quicksum(
            variable
            * float(data["orders"][order_id]["material_kg_per_part"])
            * (1.0 + float(data["elig"][printer_id, material_id]["scrap_rate"]))
            for (printer_id, mid, order_id), variable in produce.items()
            if mid == material_id
        )
        model.addCons(used <= float(material["inventory_kg"]))

    objective = quicksum(
        variable * float(data["orders"][order_id]["revenue_per_part"])
        for (printer_id, material_id, order_id), variable in produce.items()
    )
    objective -= quicksum(
        setup_var * float(data["elig"][printer_id, material_id]["setup_cost"])
        for (printer_id, material_id), setup_var in setup.items()
    )
    objective -= quicksum(
        variable
        * float(data["orders"][order_id]["print_hours_per_part"])
        / float(data["elig"][printer_id, material_id]["speed_multiplier"])
        * float(data["elig"][printer_id, material_id]["variable_cost_per_hour"])
        for (printer_id, material_id, order_id), variable in produce.items()
    )
    objective -= quicksum(
        variable
        * float(data["orders"][order_id]["material_kg_per_part"])
        * (1.0 + float(data["elig"][printer_id, material_id]["scrap_rate"]))
        * float(data["materials"][material_id]["material_cost_per_kg"])
        for (printer_id, material_id, order_id), variable in produce.items()
    )
    model.setObjective(objective, "maximize")
    return model, setup, produce


def write_solution(path: Path, model: Model, setup: dict, produce: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "printer_id", "material_id", "order_id", "value"])
        writer.writeheader()
        for (printer_id, material_id), variable in sorted(setup.items()):
            if model.getVal(variable) > 0.5:
                writer.writerow(
                    {
                        "row_type": "setup",
                        "printer_id": printer_id,
                        "material_id": material_id,
                        "order_id": "",
                        "value": "1",
                    }
                )
        for (printer_id, material_id, order_id), variable in sorted(produce.items()):
            value = round(model.getVal(variable))
            if value > 0:
                writer.writerow(
                    {
                        "row_type": "produce",
                        "printer_id": printer_id,
                        "material_id": material_id,
                        "order_id": order_id,
                        "value": str(value),
                    }
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/additive_microfactory_order_planning_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, setup, produce = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, setup, produce)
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

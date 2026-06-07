#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data, zone_can_serve


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    model = Model("airport_deicing_stochastic_resource_plan")
    trucks = {
        z: model.addVar(vtype="I", lb=0, ub=int(float(row["truck_slots"])), name=f"trucks[{z}]")
        for z, row in data["zones"].items()
    }
    type_i = {
        z: model.addVar(lb=0, ub=float(row["type_i_storage_gal"]), name=f"type_i[{z}]")
        for z, row in data["zones"].items()
    }
    type_iv = {
        z: model.addVar(lb=0, ub=float(row["type_iv_storage_gal"]), name=f"type_iv[{z}]")
        for z, row in data["zones"].items()
    }
    serve = {}
    for s in data["scenarios"]:
        for b, bank in data["banks"].items():
            for z, zone in data["zones"].items():
                if zone_can_serve(zone, bank):
                    serve[s, b, z] = model.addVar(vtype="I", lb=0, ub=data["demand"][s, b], name=f"serve[{s},{b},{z}]")
    worst_shortfall = model.addVar(lb=0, name="worst_critical_shortfall")

    model.addCons(quicksum(trucks.values()) <= float(data["config"]["total_trucks"]))
    model.addCons(quicksum(type_i.values()) <= float(data["config"]["total_type_i_gallons"]))
    model.addCons(quicksum(type_iv.values()) <= float(data["config"]["total_type_iv_gallons"]))

    expected_operating = 0
    for s, scenario in data["scenarios"].items():
        scenario_cost_terms = []
        critical_shortfall_terms = []
        for b, bank in data["banks"].items():
            demand = data["demand"][s, b]
            served = quicksum(var for (ss, bb, _), var in serve.items() if ss == s and bb == b)
            model.addCons(served <= demand, name=f"demand[{s},{b}]")
            floor = float(bank["min_service_rate"]) * demand
            model.addCons(served >= floor, name=f"floor[{s},{b}]")
            unserved = demand - served
            scenario_cost_terms.append(unserved * float(bank["cancel_penalty_per_flight"]))
            critical_shortfall_terms.append(unserved)
        model.addCons(worst_shortfall >= quicksum(critical_shortfall_terms), name=f"tail[{s}]")

        for z, zone in data["zones"].items():
            model.addCons(
                quicksum(
                    float(data["banks"][b]["service_min_per_flight"])
                    * float(scenario["service_time_multiplier"])
                    * var
                    for (ss, b, zz), var in serve.items()
                    if ss == s and zz == z
                )
                <= trucks[z] * float(data["config"]["shift_minutes"]),
                name=f"work[{s},{z}]",
            )
            i_use = quicksum(
                float(data["banks"][b]["type_i_gal_per_flight"]) * float(scenario["fluid_use_multiplier"]) * var
                for (ss, b, zz), var in serve.items()
                if ss == s and zz == z
            )
            iv_use = quicksum(
                float(data["banks"][b]["type_iv_gal_per_flight"]) * float(scenario["fluid_use_multiplier"]) * var
                for (ss, b, zz), var in serve.items()
                if ss == s and zz == z
            )
            model.addCons(i_use <= type_i[z], name=f"type_i[{s},{z}]")
            model.addCons(iv_use <= type_iv[z], name=f"type_iv[{s},{z}]")
            runoff_factor = (1.0 - float(zone["glycol_capture_rate"])) * float(scenario["runoff_multiplier"])
            scenario_cost_terms.append((i_use + iv_use) * runoff_factor * float(data["config"]["runoff_penalty_per_gallon"]))
            scenario_cost_terms.append(
                quicksum(
                    var
                    * float(data["banks"][b]["delay_penalty_per_flight"])
                    * float(zone["taxi_delay_min"])
                    / 10.0
                    for (ss, b, zz), var in serve.items()
                    if ss == s and zz == z
                )
            )
        expected_operating += float(scenario["probability"]) * quicksum(scenario_cost_terms)

    staging = (
        quicksum(trucks.values()) * float(data["config"]["truck_staging_cost"])
        + quicksum(type_i.values()) * float(data["config"]["type_i_staging_cost_per_gallon"])
        + quicksum(type_iv.values()) * float(data["config"]["type_iv_staging_cost_per_gallon"])
    )
    objective = staging + expected_operating + worst_shortfall * float(data["config"]["critical_tail_penalty"])
    model.setObjective(objective, "minimize")
    return model, trucks, type_i, type_iv, serve


def write_solution(path: Path, model: Model, trucks: dict, type_i: dict, type_iv: dict, serve: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "zone_id", "scenario_id", "bank_id", "value"])
        writer.writeheader()
        for z, var in sorted(trucks.items()):
            writer.writerow({"row_type": "truck", "zone_id": z, "scenario_id": "", "bank_id": "", "value": int(round(model.getVal(var)))})
        for z, var in sorted(type_i.items()):
            writer.writerow({"row_type": "type_i", "zone_id": z, "scenario_id": "", "bank_id": "", "value": f"{model.getVal(var):.8f}"})
        for z, var in sorted(type_iv.items()):
            writer.writerow({"row_type": "type_iv", "zone_id": z, "scenario_id": "", "bank_id": "", "value": f"{model.getVal(var):.8f}"})
        for (s, b, z), var in sorted(serve.items()):
            value = round(model.getVal(var))
            if value > 0:
                writer.writerow({"row_type": "serve", "zone_id": z, "scenario_id": s, "bank_id": b, "value": int(value)})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/airport_deicing_stochastic_resource_plan_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, trucks, type_i, type_iv, serve = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")

    write_solution(args.output, model, trucks, type_i, type_iv, serve)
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
        "total_trucks": evaluation["total_trucks"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

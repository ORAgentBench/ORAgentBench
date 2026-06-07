#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_solution import (  # noqa: E402
    DEFAULT_ENV_DIR,
    compute_components,
    evaluate,
    f,
    is_allowed,
    load_data,
    slot_allowed,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    model = Model("IndustryOR_34_medium_blueriver_container_loading")

    allowed_pairs = [
        (container_id, sku_id)
        for container_id in data["containers"]
        for sku_id in data["skus"]
        if is_allowed(data, container_id, sku_id)
    ]
    load = {
        key: model.addVar(lb=0.0, vtype="I", name=f"load[{key[0]},{key[1]}]")
        for key in allowed_pairs
    }
    present = {
        key: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"present[{key[0]},{key[1]}]")
        for key in allowed_pairs
    }
    use = {
        container_id: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"use[{container_id}]")
        for container_id in data["containers"]
    }
    feasible_slots = [
        (container_id, slot_id)
        for container_id in data["containers"]
        for slot_id in data["loading_slots"]
        if slot_allowed(data, container_id, slot_id)
    ]
    schedule = {
        key: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"schedule[{key[0]},{key[1]}]")
        for key in feasible_slots
    }
    slot_weight = {
        key: model.addVar(lb=0.0, name=f"slot_weight[{key[0]},{key[1]}]")
        for key in feasible_slots
    }
    load_at_slot = {
        (container_id, sku_id, slot_id): model.addVar(lb=0.0, vtype="I", name=f"load_at_slot[{container_id},{sku_id},{slot_id}]")
        for (container_id, sku_id) in allowed_pairs
        for slot_id in data["loading_slots"]
        if (container_id, slot_id) in schedule
    }

    def x(container_id: str, sku_id: str):
        return load.get((container_id, sku_id), 0.0)

    def z(container_id: str, sku_id: str):
        return present.get((container_id, sku_id), 0.0)

    objective = quicksum(f(row, "fixed_cost") * use[container_id] for container_id, row in data["containers"].items())
    objective += quicksum(
        f(data["skus"][sku_id], "handling_cost_per_unit") * load[container_id, sku_id]
        for container_id, sku_id in allowed_pairs
    )
    objective += quicksum(
        f(data["loading_slots"][slot_id], "slot_cost") * schedule[container_id, slot_id]
        for container_id, slot_id in feasible_slots
    )
    model.setObjective(objective, "minimize")

    for sku_id, sku in data["skus"].items():
        model.addCons(
            quicksum(x(container_id, sku_id) for container_id in data["containers"])
            == f(sku, "required_units"),
            name=f"fulfill[{sku_id}]",
        )

    for container_id, container in data["containers"].items():
        weight = quicksum(
            f(sku, "unit_weight_tons") * x(container_id, sku_id)
            for sku_id, sku in data["skus"].items()
        )
        pallets = quicksum(
            f(sku, "pallet_positions") * x(container_id, sku_id)
            for sku_id, sku in data["skus"].items()
        )
        model.addCons(weight <= f(container, "max_weight_tons") * use[container_id], name=f"max_weight[{container_id}]")
        model.addCons(weight >= f(container, "min_weight_tons") * use[container_id], name=f"min_weight[{container_id}]")
        model.addCons(pallets <= f(container, "pallet_capacity") * use[container_id], name=f"pallets[{container_id}]")

        container_slots = [
            slot_id
            for slot_id in data["loading_slots"]
            if (container_id, slot_id) in schedule
        ]
        model.addCons(
            quicksum(schedule[container_id, slot_id] for slot_id in container_slots) == use[container_id],
            name=f"schedule_once[{container_id}]",
        )
        for slot_id in container_slots:
            slot = data["loading_slots"][slot_id]
            var = schedule[container_id, slot_id]
            assigned_weight = slot_weight[container_id, slot_id]
            model.addCons(assigned_weight <= weight, name=f"slot_weight_link_hi[{container_id},{slot_id}]")
            model.addCons(assigned_weight <= f(container, "max_weight_tons") * var, name=f"slot_weight_use_hi[{container_id},{slot_id}]")
            model.addCons(
                assigned_weight >= weight - f(container, "max_weight_tons") * (1 - var),
                name=f"slot_weight_link_lo[{container_id},{slot_id}]",
            )
            model.addCons(
                assigned_weight <= f(slot, "max_loaded_weight_tons"),
                name=f"slot_weight_max[{container_id},{slot_id}]",
            )

        for sku_id, sku in data["skus"].items():
            if (container_id, sku_id) in load:
                model.addCons(load[container_id, sku_id] <= f(sku, "required_units") * present[container_id, sku_id], name=f"link_present[{container_id},{sku_id}]")
                model.addCons(present[container_id, sku_id] <= use[container_id], name=f"link_use[{container_id},{sku_id}]")
                for slot_id in container_slots:
                    if (container_id, sku_id, slot_id) in load_at_slot:
                        model.addCons(load_at_slot[container_id, sku_id, slot_id] <= load[container_id, sku_id], name=f"slot_load_link_hi[{container_id},{sku_id},{slot_id}]")
                        model.addCons(load_at_slot[container_id, sku_id, slot_id] <= f(sku, "required_units") * schedule[container_id, slot_id], name=f"slot_load_sched_hi[{container_id},{sku_id},{slot_id}]")
                        model.addCons(load_at_slot[container_id, sku_id, slot_id] >= load[container_id, sku_id] - f(sku, "required_units") * (1 - schedule[container_id, slot_id]), name=f"slot_load_link_lo[{container_id},{sku_id},{slot_id}]")

        for row in data["container_minimum_skus"]:
            if row["applies_to_container_type"] == "ALL" or row["applies_to_container_type"] == container["container_type"]:
                model.addCons(
                    x(container_id, row["sku_id"]) >= f(row, "min_units_per_used_container") * use[container_id],
                    name=f"minimum_sku[{container_id},{row['sku_id']}]",
                )

        for row in data["companion_rules"]:
            model.addCons(
                x(container_id, row["companion_sku"])
                >= f(row, "min_companion_per_trigger") * x(container_id, row["trigger_sku"]),
                name=f"companion[{container_id},{row['trigger_sku']},{row['companion_sku']}]",
            )

        for row in data["pair_conflicts"]:
            if (container_id, row["sku_id"]) in present or (container_id, row["conflict_sku_id"]) in present:
                model.addCons(
                    z(container_id, row["sku_id"]) + z(container_id, row["conflict_sku_id"]) <= 1,
                    name=f"conflict[{container_id},{row['sku_id']},{row['conflict_sku_id']}]",
                )

        for row in data["family_weight_share_rules"]:
            if not (row["applies_to_container_type"] == "ALL" or row["applies_to_container_type"] == container["container_type"]):
                continue
            family_weight = quicksum(
                f(sku, "unit_weight_tons") * x(container_id, sku_id)
                for sku_id, sku in data["skus"].items()
                if sku["sku_family"] == row["sku_family"]
            )
            model.addCons(family_weight <= f(row, "max_weight_share") * weight, name=f"family_share[{container_id},{row['sku_family']}]")

    for row in data["sku_split_rules"]:
        sku_id = row["sku_id"]
        for container_id in data["containers"]:
            if (container_id, sku_id) in load:
                model.addCons(
                    load[container_id, sku_id] <= f(row, "max_units_per_container"),
                    name=f"split_max[{container_id},{sku_id}]",
                )
        model.addCons(
            quicksum(z(container_id, sku_id) for container_id in data["containers"])
            >= f(row, "min_distinct_containers"),
            name=f"split_min_distinct[{sku_id}]",
        )

    for (window,), row in data["customs_window_capacity"].items():
        window_containers = [
            container_id
            for container_id, container in data["containers"].items()
            if container["customs_window"] == window
        ]
        model.addCons(
            quicksum(use[container_id] for container_id in window_containers) <= f(row, "max_used_containers"),
            name=f"customs_window_count[{window}]",
        )
        model.addCons(
            quicksum(
                f(sku, "unit_weight_tons") * x(container_id, sku_id)
                for container_id in window_containers
                for sku_id, sku in data["skus"].items()
            )
            <= f(row, "max_weight_tons"),
            name=f"customs_window_weight[{window}]",
        )

    for row in data["wave_commitments"]:
        wave_keys = [
            container_id
            for container_id, container in data["containers"].items()
            if container["wave"] == row["wave"] and (container_id, row["sku_id"]) in load
        ]
        if not wave_keys:
            if f(row, "min_units") > 0 or (row["max_units"].strip() and f(row, "max_units") < 0):
                raise ValueError(f"Unsatisfiable wave commitment without compatible variables: {row}")
            continue
        total = quicksum(x(container_id, row["sku_id"]) for container_id in wave_keys)
        model.addCons(total >= f(row, "min_units"), name=f"wave_min[{row['sku_id']},{row['wave']}]")
        if row["max_units"].strip():
            model.addCons(total <= f(row, "max_units"), name=f"wave_max[{row['sku_id']},{row['wave']}]")

    for row in data["lane_commitments"]:
        lane_keys = [
            container_id
            for container_id, container in data["containers"].items()
            if container["lane"] == row["lane"] and (container_id, row["sku_id"]) in load
        ]
        if not lane_keys:
            if f(row, "min_units") > 0:
                raise ValueError(f"Unsatisfiable lane commitment without compatible variables: {row}")
            continue
        total = quicksum(x(container_id, row["sku_id"]) for container_id in lane_keys)
        model.addCons(total >= f(row, "min_units"), name=f"lane_min[{row['sku_id']},{row['lane']}]")
        if row["max_units"].strip():
            model.addCons(total <= f(row, "max_units"), name=f"lane_max[{row['sku_id']},{row['lane']}]")

    for row in data["lane_sku_balance"]:
        lane_keys = [
            container_id
            for container_id, container in data["containers"].items()
            if container["lane"] == row["lane"] and (container_id, row["sku_id"]) in load
        ]
        if not lane_keys:
            if f(row, "min_units", 0.0) > 0:
                raise ValueError(f"Unsatisfiable lane balance without compatible variables: {row}")
            continue
        total = quicksum(x(container_id, row["sku_id"]) for container_id in lane_keys)
        if row["min_units"].strip():
            model.addCons(total >= f(row, "min_units"), name=f"lane_balance_min[{row['sku_id']},{row['lane']}]")
        if row["max_units"].strip():
            model.addCons(total <= f(row, "max_units"), name=f"lane_balance_max[{row['sku_id']},{row['lane']}]")

    for row in data["sku_sequence_rules"]:
        sku_id = row["sku_id"]
        relevant = [(container_id, slot_id) for container_id in data["containers"] for slot_id in data["loading_slots"] if (container_id, sku_id, slot_id) in load_at_slot]
        if row["min_sequence"].strip():
            min_seq = f(row, "min_sequence")
            for container_id, slot_id in relevant:
                if f(data["loading_slots"][slot_id], "sequence") + 1e-9 < min_seq:
                    model.addCons(load_at_slot[container_id, sku_id, slot_id] == 0, name=f"sku_min_sequence[{container_id},{sku_id},{slot_id}]")
        if row["max_sequence"].strip():
            max_seq = f(row, "max_sequence")
            for container_id, slot_id in relevant:
                if f(data["loading_slots"][slot_id], "sequence") > max_seq + 1e-9:
                    model.addCons(load_at_slot[container_id, sku_id, slot_id] == 0, name=f"sku_max_sequence[{container_id},{sku_id},{slot_id}]")
        if row["max_weighted_average_sequence"].strip():
            model.addCons(
                quicksum(f(data["loading_slots"][slot_id], "sequence") * load_at_slot[container_id, sku_id, slot_id] for container_id, slot_id in relevant)
                <= f(row, "max_weighted_average_sequence") * f(data["skus"][sku_id], "required_units"),
                name=f"sku_avg_sequence[{sku_id}]",
            )

    for row in data["lane_document_rules"]:
        lane_containers = [
            container_id
            for container_id, container in data["containers"].items()
            if container["lane"] == row["lane"]
        ]
        controlled = quicksum(x(container_id, row["controlled_sku"]) for container_id in lane_containers)
        documented = quicksum(x(container_id, row["document_sku"]) for container_id in lane_containers)
        model.addCons(
            documented >= f(row, "min_document_units_per_control_unit") * controlled,
            name=f"lane_document[{row['lane']},{row['controlled_sku']},{row['document_sku']}]",
        )

    for slot_id in data["loading_slots"]:
        slot_containers = [
            container_id
            for container_id in data["containers"]
            if (container_id, slot_id) in schedule
        ]
        model.addCons(
            quicksum(schedule[container_id, slot_id] for container_id in slot_containers) <= 1,
            name=f"slot_capacity[{slot_id}]",
        )

    for period_id, capacity in data["bay_resource_capacity"].items():
        period_keys = [
            (container_id, slot_id)
            for container_id, slot_id in feasible_slots
            if data["loading_slots"][slot_id]["period_id"] == period_id
        ]
        model.addCons(
            quicksum(schedule[container_id, slot_id] for container_id, slot_id in period_keys)
            <= f(capacity, "max_scheduled_containers"),
            name=f"period_count[{period_id}]",
        )
        model.addCons(
            quicksum(
                f(data["handling_requirements"][data["containers"][container_id]["container_type"]], "forklift_hours")
                * schedule[container_id, slot_id]
                for container_id, slot_id in period_keys
            )
            <= f(capacity, "forklift_hours"),
            name=f"period_forklift[{period_id}]",
        )
        model.addCons(
            quicksum(
                f(data["handling_requirements"][data["containers"][container_id]["container_type"]], "inspection_hours")
                * schedule[container_id, slot_id]
                for container_id, slot_id in period_keys
            )
            <= f(capacity, "inspection_hours"),
            name=f"period_inspection[{period_id}]",
        )
        model.addCons(
            quicksum(
                f(data["handling_requirements"][data["containers"][container_id]["container_type"]], "dg_escort_units")
                * schedule[container_id, slot_id]
                for container_id, slot_id in period_keys
            )
            <= f(capacity, "dg_escort_units"),
            name=f"period_dg_escort[{period_id}]",
        )
        model.addCons(
            quicksum(
                f(data["handling_requirements"][data["containers"][container_id]["container_type"]], "reefer_plug_units")
                * schedule[container_id, slot_id]
                for container_id, slot_id in period_keys
            )
            <= f(capacity, "reefer_plug_slots"),
            name=f"period_reefer_plugs[{period_id}]",
        )
        model.addCons(
            quicksum(slot_weight[container_id, slot_id] for container_id, slot_id in period_keys)
            <= f(capacity, "max_loaded_weight_tons"),
            name=f"period_weight[{period_id}]",
        )

    return model, data, {"load": load, "use": use, "schedule": schedule}


def write_solution(path: Path, model: Model, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "container_id", "sku_id", "slot_id", "quantity"])
        writer.writeheader()
        for container_id, var in variables["use"].items():
            value = round(model.getVal(var))
            if value:
                writer.writerow({"variable": "use", "container_id": container_id, "sku_id": "", "slot_id": "", "quantity": value})
        for (container_id, sku_id), var in variables["load"].items():
            value = round(model.getVal(var))
            if value:
                writer.writerow({"variable": "load", "container_id": container_id, "sku_id": sku_id, "slot_id": "", "quantity": value})
        for (container_id, slot_id), var in variables["schedule"].items():
            value = round(model.getVal(var))
            if value:
                writer.writerow({"variable": "schedule", "container_id": container_id, "sku_id": "", "slot_id": slot_id, "quantity": value})


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    model, data, variables = build_model(env_dir)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    if quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")
    write_solution(output, model, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {evaluation}")
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    return {
        "status": status,
        "objective": float(evaluation["total_cost"]),
        "total_cost": float(evaluation["total_cost"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": {
            key: evaluation[key]
            for key in ("fixed_cost", "handling_cost", "schedule_cost", "containers_used", "total_weight_tons", "total_cost")
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_34_medium reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_34_medium_reference_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

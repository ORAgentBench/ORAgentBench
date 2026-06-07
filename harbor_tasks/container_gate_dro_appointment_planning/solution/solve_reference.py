#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, SCIP_PARAMEMPHASIS, SCIP_PARAMSETTING, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    allowed_slots,
    f,
    i,
    load_data,
    ordered_slots,
    scenario_probability,
    slot_index,
    validate_and_score,
)


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    slots = ordered_slots(data)
    config = data["config"]
    scenarios = data["scenarios"]
    classes = data["classes"]
    blocks = data["blocks"]
    eligibility = data["eligibility"]
    tail_mass = max(1.0 - float(config["tail_risk_alpha"]), 1e-6)

    model = Model("container_gate_dro_appointment_planning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    model.setParam("display/freq", 5000)
    model.setParam("parallel/maxnthreads", 1)
    model.setParam("randomization/randomseedshift", 17)
    model.setHeuristics(SCIP_PARAMSETTING.AGGRESSIVE)
    model.setEmphasis(SCIP_PARAMEMPHASIS.PHASEIMPROVE, quiet=True)

    max_demand_by_slot_class = {}
    for slot_id in slots:
        for class_id, truck_class in classes.items():
            demand_max = max(data["demand"][(sid, slot_id, class_id)] for sid in scenarios)
            ub = demand_max if slot_id in allowed_slots(truck_class) else 0
            max_demand_by_slot_class[(slot_id, class_id)] = ub

    quota = {
        (slot_id, class_id): model.addVar(
            vtype="I",
            lb=0.0,
            ub=float(max_demand_by_slot_class[(slot_id, class_id)]),
            name=f"quota_{slot_id}_{class_id}",
        )
        for slot_id in slots
        for class_id in classes
    }
    team = {
        (slot_id, block_id): model.addVar(
            vtype="I",
            lb=0.0,
            ub=float(i(block, "max_extra_teams")),
            name=f"team_{slot_id}_{block_id}",
        )
        for slot_id in slots
        for block_id, block in blocks.items()
    }
    admit = {
        (scenario_id, slot_id, class_id): model.addVar(
            vtype="I",
            lb=0.0,
            ub=float(data["demand"][(scenario_id, slot_id, class_id)]),
            name=f"admit_{scenario_id}_{slot_id}_{class_id}",
        )
        for scenario_id in scenarios
        for slot_id in slots
        for class_id in classes
    }
    service = {
        (scenario_id, slot_id, class_id, block_id): model.addVar(
            vtype="I",
            lb=0.0,
            ub=float(sum(data["demand"][(scenario_id, t, class_id)] for t in slots)),
            name=f"service_{scenario_id}_{slot_id}_{class_id}_{block_id}",
        )
        for scenario_id in scenarios
        for slot_id in slots
        for (class_id, block_id) in eligibility
        if slot_index(data, slot_id) <= i(classes[class_id], "latest_service_slot")
    }

    for slot_id in slots:
        slot_quota = quicksum(quota[(slot_id, class_id)] for class_id in classes)
        model.addCons(slot_quota >= i(data["slots"][slot_id], "min_quota"), name=f"min_quota_{slot_id}")
        model.addCons(
            quicksum(team[(slot_id, block_id)] for block_id in blocks) <= int(config["max_extra_teams_per_slot"]),
            name=f"slot_team_cap_{slot_id}",
        )
        for pool in data["team_pool_limits"]:
            if pool["slot_id"] != slot_id:
                continue
            pool_blocks = [part for part in pool["blocks"].split("|") if part]
            model.addCons(
                quicksum(team[(slot_id, block_id)] for block_id in pool_blocks) <= i(pool, "max_extra_teams"),
                name=f"team_pool_{slot_id}_{pool['pool_id']}",
            )
    model.addCons(
        quicksum(quota[(slot_id, class_id)] for slot_id in slots for class_id in classes)
        >= int(config["minimum_total_quota"]),
        name="min_total_quota",
    )
    model.addCons(
        quicksum(quota[(slot_id, class_id)] for slot_id in slots for class_id in classes)
        <= int(config["maximum_total_quota"]),
        name="max_total_quota",
    )
    for left, right in zip(slots, slots[1:]):
        left_total = quicksum(quota[(left, class_id)] for class_id in classes)
        right_total = quicksum(quota[(right, class_id)] for class_id in classes)
        model.addCons(right_total - left_total <= int(config["quota_ramp_limit"]), name=f"quota_ramp_up_{right}")
        model.addCons(left_total - right_total <= int(config["quota_ramp_limit"]), name=f"quota_ramp_down_{right}")

    fixed_cost = (
        quicksum(quota[(slot_id, class_id)] for slot_id in slots for class_id in classes) * float(config["quota_admin_cost"])
        + quicksum(team[(slot_id, block_id)] for slot_id in slots for block_id in blocks) * float(config["extra_team_cost"])
    )

    scenario_cost_expr = {}
    for scenario_id, scenario in scenarios.items():
        sc_cost = 0.0
        cumulative_admit = defaultdict(float)
        cumulative_service = defaultdict(float)
        for slot_id in slots:
            for class_id, truck_class in classes.items():
                model.addCons(
                    admit[(scenario_id, slot_id, class_id)] <= quota[(slot_id, class_id)],
                    name=f"admit_quota_{scenario_id}_{slot_id}_{class_id}",
                )
                if slot_id not in allowed_slots(truck_class):
                    model.addCons(admit[(scenario_id, slot_id, class_id)] == 0, name=f"admit_allowed_{scenario_id}_{slot_id}_{class_id}")
                unmet = data["demand"][(scenario_id, slot_id, class_id)] - admit[(scenario_id, slot_id, class_id)]
                sc_cost += unmet * f(truck_class, "shortage_penalty")

            model.addCons(
                quicksum(admit[(scenario_id, slot_id, class_id)] for class_id in classes)
                <= math.floor(i(data["slots"][slot_id], "base_gate_capacity") * f(scenario, "gate_multiplier") + 1e-6),
                name=f"gate_cap_{scenario_id}_{slot_id}",
            )
            model.addCons(
                quicksum(
                    admit[(scenario_id, slot_id, class_id)]
                    for class_id, truck_class in classes.items()
                    if i(truck_class, "reefer_flag")
                )
                <= i(data["slots"][slot_id], "reefer_inspection_limit"),
                name=f"reefer_cap_{scenario_id}_{slot_id}",
            )
            model.addCons(
                quicksum(
                    admit[(scenario_id, slot_id, class_id)] * f(truck_class, "exposure_units")
                    for class_id, truck_class in classes.items()
                )
                <= f(data["slots"][slot_id], "drayage_exposure_cap"),
                name=f"exposure_cap_{scenario_id}_{slot_id}",
            )
            for mix in data["mix_limits"]:
                if mix["slot_id"] != slot_id:
                    continue
                mix_classes = [part for part in mix["classes"].split("|") if part]
                model.addCons(
                    quicksum(admit[(scenario_id, slot_id, class_id)] for class_id in mix_classes)
                    <= i(mix, "max_admissions"),
                    name=f"mix_{scenario_id}_{slot_id}_{mix['rule_id']}",
                )

            for block_id, block in blocks.items():
                used_work_terms = []
                for class_id in classes:
                    var = service.get((scenario_id, slot_id, class_id, block_id))
                    if var is None:
                        continue
                    elig = eligibility[(class_id, block_id)]
                    used_work_terms.append(var * f(elig, "work_units"))
                    sc_cost += var * f(elig, "handling_cost")
                capacity = (
                    f(block, "base_work_units") + team[(slot_id, block_id)] * float(config["team_work_unit_gain"])
                ) * data["block_capacity_multiplier"][(scenario_id, slot_id, block_id)]
                model.addCons(quicksum(used_work_terms) <= capacity, name=f"work_cap_{scenario_id}_{slot_id}_{block_id}")

            for class_id, truck_class in classes.items():
                cumulative_admit[class_id] = cumulative_admit[class_id] + admit[(scenario_id, slot_id, class_id)]
                cumulative_service[class_id] = cumulative_service[class_id] + quicksum(
                    service.get((scenario_id, slot_id, class_id, block_id), 0.0) for block_id in blocks
                )
                queue = cumulative_admit[class_id] - cumulative_service[class_id]
                model.addCons(queue >= 0, name=f"no_early_service_{scenario_id}_{slot_id}_{class_id}")
                sc_cost += queue * f(truck_class, "waiting_cost_per_slot")
                if i(truck_class, "cutoff_zero_queue") and slot_index(data, slot_id) >= i(truck_class, "latest_service_slot"):
                    model.addCons(queue == 0, name=f"cutoff_queue_{scenario_id}_{slot_id}_{class_id}")
            model.addCons(
                quicksum(cumulative_admit[class_id] - cumulative_service[class_id] for class_id in classes)
                <= i(data["slots"][slot_id], "queue_limit_trucks"),
                name=f"queue_cap_{scenario_id}_{slot_id}",
            )
            for commitment in data["service_commitments"]:
                if commitment["scenario_id"] != scenario_id or commitment["by_slot_id"] != slot_id:
                    continue
                model.addCons(
                    cumulative_service[commitment["class_id"]] >= i(commitment, "min_served_trucks"),
                    name=f"service_commit_{scenario_id}_{slot_id}_{commitment['class_id']}",
                )

        for class_id in classes:
            model.addCons(cumulative_service[class_id] == cumulative_admit[class_id], name=f"end_service_{scenario_id}_{class_id}")
        scenario_cost_expr[scenario_id] = sc_cost

    eta = model.addVar(lb=0.0, name="tail_eta")
    excess = {scenario_id: model.addVar(lb=0.0, name=f"tail_excess_{scenario_id}") for scenario_id in scenarios}
    for scenario_id in scenarios:
        model.addCons(excess[scenario_id] >= scenario_cost_expr[scenario_id] - eta, name=f"tail_link_{scenario_id}")
    expected_cost = quicksum(scenario_probability(data, sid) * scenario_cost_expr[sid] for sid in scenarios)
    cvar_cost = eta + quicksum(scenario_probability(data, sid) * excess[sid] for sid in scenarios) / tail_mass
    model.setObjective(fixed_cost + expected_cost + float(config["tail_risk_weight"]) * cvar_cost, "minimize")

    model.optimize()
    return model, quota, team, admit, service


def var_value(model: Model, var) -> int:
    return int(round(max(0.0, model.getVal(var))))


def write_solution(output_path: Path, model: Model, quota, team, admit, service) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for (slot_id, class_id), var in sorted(quota.items()):
            value = var_value(model, var)
            if value:
                writer.writerow(
                    {
                        "row_type": "quota",
                        "scenario_id": "",
                        "slot_id": slot_id,
                        "class_id": class_id,
                        "block_id": "",
                        "value": value,
                    }
                )
        for (slot_id, block_id), var in sorted(team.items()):
            value = var_value(model, var)
            if value:
                writer.writerow(
                    {
                        "row_type": "team",
                        "scenario_id": "",
                        "slot_id": slot_id,
                        "class_id": "",
                        "block_id": block_id,
                        "value": value,
                    }
                )
        for (scenario_id, slot_id, class_id), var in sorted(admit.items()):
            value = var_value(model, var)
            if value:
                writer.writerow(
                    {
                        "row_type": "admit",
                        "scenario_id": scenario_id,
                        "slot_id": slot_id,
                        "class_id": class_id,
                        "block_id": "",
                        "value": value,
                    }
                )
        for (scenario_id, slot_id, class_id, block_id), var in sorted(service.items()):
            value = var_value(model, var)
            if value:
                writer.writerow(
                    {
                        "row_type": "service",
                        "scenario_id": scenario_id,
                        "slot_id": slot_id,
                        "class_id": class_id,
                        "block_id": block_id,
                        "value": value,
                    }
                )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/container_gate_dro_appointment_planning_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, quota, team, admit, service = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    status = str(model.getStatus())
    if model.getNSols() < 1:
        raise RuntimeError(f"SCIP did not find a feasible solution; status={status}")

    write_solution(args.output, model, quota, team, admit, service)
    evaluation = validate_and_score(args.output, args.env_dir)
    payload = {
        "status": status,
        "objective": evaluation.get("objective"),
        "best_bound": float(model.getDualbound()) if math.isfinite(model.getDualbound()) else None,
        "gap": float(model.getGap()) if math.isfinite(model.getGap()) else None,
        "solutions": int(model.getNSols()),
        "output": str(args.output),
        "evaluation_feasible": evaluation.get("feasible"),
        "evaluation_error_count": evaluation.get("error_count"),
    }
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

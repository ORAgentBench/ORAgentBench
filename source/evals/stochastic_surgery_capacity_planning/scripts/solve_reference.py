#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    block_eligible,
    case_duration,
    emergency_minutes_for,
    flag,
    intervals_overlap,
    load_data,
    to_float,
    to_int,
    validate_and_score,
)


def build_and_solve(
    env_dir: Path,
    time_limit: float,
    mip_gap: float,
    quiet: bool,
) -> tuple[dict[str, str | None], dict[str, int], dict[str, int], dict[str, float | str]]:
    data = load_data(env_dir)
    config = data["config"]
    cases = data["cases"]
    blocks = data["blocks"]
    surgeons = data["surgeons"]
    equipment_pools = data["equipment_pools"]
    scenarios = data["scenarios"]

    model = Model("stochastic_surgery_capacity_planning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    eligible: dict[tuple[str, str], bool] = {}
    x = {}
    for case_id, case in cases.items():
        for block_id, block in blocks.items():
            ok, _ = block_eligible(case, block)
            eligible[(case_id, block_id)] = ok
            if ok:
                x[(case_id, block_id)] = model.addVar(vtype="B", name=f"x_{case_id}_{block_id}")

    defer = {case_id: model.addVar(vtype="B", name=f"defer_{case_id}") for case_id in cases}
    opened = {block_id: model.addVar(vtype="B", name=f"open_{block_id}") for block_id in blocks}

    for case_id in cases:
        model.addCons(
            quicksum(x[(case_id, block_id)] for block_id in blocks if (case_id, block_id) in x) + defer[case_id] == 1,
            name=f"assign_or_defer_{case_id}",
        )

    for block_id, block in blocks.items():
        assigned = [x[(case_id, block_id)] for case_id in cases if (case_id, block_id) in x]
        if assigned:
            model.addCons(quicksum(assigned) <= to_int(block, "max_cases") * opened[block_id], name=f"max_cases_{block_id}")
            model.addCons(opened[block_id] <= quicksum(assigned), name=f"open_link_{block_id}")
            model.addCons(
                quicksum(x[(case_id, block_id)] for case_id in cases if (case_id, block_id) in x and flag(cases[case_id], "high_acuity"))
                <= to_int(block, "max_high_acuity"),
                name=f"high_acuity_{block_id}",
            )
            model.addCons(
                quicksum(x[(case_id, block_id)] for case_id in cases if (case_id, block_id) in x and flag(cases[case_id], "infection_flag"))
                <= 1,
                name=f"infection_{block_id}",
            )
            n_cases = quicksum(assigned)
            planned_minutes = (
                quicksum(
                    to_float(cases[case_id], "expected_duration_min") * x[(case_id, block_id)]
                    for case_id in cases
                    if (case_id, block_id) in x
                )
                + float(config["first_case_setup_minutes"]) * opened[block_id]
                + float(config["turnover_minutes"]) * (n_cases - opened[block_id])
            )
            model.addCons(
                planned_minutes
                <= (to_float(block, "regular_minutes") + float(config["max_planned_overtime_minutes"])) * opened[block_id],
                name=f"planned_room_span_{block_id}",
            )
            for var in assigned:
                model.addCons(var <= opened[block_id])
        else:
            model.addCons(opened[block_id] == 0, name=f"closed_{block_id}")

    for (day, anesthesia_type), limit in data["anesthesia_limits"].items():
        vars_for_limit = [
            x[(case_id, block_id)]
            for case_id, case in cases.items()
            for block_id, block in blocks.items()
            if (case_id, block_id) in x and to_int(block, "day") == day and case["anesthesia_type"] == anesthesia_type
        ]
        if vars_for_limit:
            model.addCons(quicksum(vars_for_limit) <= limit, name=f"anes_{day}_{anesthesia_type}")

    for surgeon_id, surgeon in surgeons.items():
        for day in range(1, int(config["planning_days"]) + 1):
            vars_for_surgeon_day = [
                x[(case_id, block_id)]
                for case_id, case in cases.items()
                for block_id, block in blocks.items()
                if (case_id, block_id) in x
                and case["primary_surgeon"] == surgeon_id
                and to_int(block, "day") == day
            ]
            if vars_for_surgeon_day:
                model.addCons(
                    quicksum(vars_for_surgeon_day) <= to_int(surgeon, "max_cases_per_day"),
                    name=f"surgeon_cases_{surgeon_id}_{day}",
                )
                model.addCons(
                    quicksum(
                        to_float(cases[case_id], "expected_duration_min") * x[(case_id, block_id)]
                        for case_id, case in cases.items()
                        for block_id, block in blocks.items()
                        if (case_id, block_id) in x
                        and case["primary_surgeon"] == surgeon_id
                        and to_int(block, "day") == day
                    )
                    <= to_float(surgeon, "max_minutes_per_day"),
                    name=f"surgeon_minutes_{surgeon_id}_{day}",
                )

    for pool_id, pool in equipment_pools.items():
        for day in range(1, int(config["planning_days"]) + 1):
            vars_for_pool_day = [
                x[(case_id, block_id)]
                for case_id, case in cases.items()
                for block_id, block in blocks.items()
                if (case_id, block_id) in x
                and case.get("equipment_pool") == pool_id
                and to_int(block, "day") == day
            ]
            if vars_for_pool_day:
                model.addCons(
                    quicksum(vars_for_pool_day) <= to_int(pool, "max_uses_per_day"),
                    name=f"equipment_uses_{pool_id}_{day}",
                )

    first_stage = quicksum(to_float(case, "defer_penalty") * defer[case_id] for case_id, case in cases.items())
    for block_id, block in blocks.items():
        first_stage += to_float(block, "open_cost") * opened[block_id]
    for case_id, case in cases.items():
        for block_id, block in blocks.items():
            if (case_id, block_id) in x:
                tardy_days = max(0, to_int(block, "day") - to_int(case, "due_day"))
                if tardy_days:
                    first_stage += (
                        tardy_days
                        * to_float(case, "priority_weight")
                        * float(config["tardiness_cost_per_priority_day"])
                        * x[(case_id, block_id)]
                    )

    scenario_cost_exprs = {}
    for scenario_id, scenario in scenarios.items():
        scenario_cost = 0.0
        for block_id, block in blocks.items():
            assigned_vars = [x[(case_id, block_id)] for case_id in cases if (case_id, block_id) in x]
            if not assigned_vars:
                continue
            n_cases = quicksum(assigned_vars)
            elective_minutes = quicksum(
                case_duration(cases[case_id], scenario) * x[(case_id, block_id)]
                for case_id in cases
                if (case_id, block_id) in x
            )
            load = (
                elective_minutes
                + float(config["first_case_setup_minutes"]) * opened[block_id]
                + float(config["turnover_minutes"]) * (n_cases - opened[block_id])
                + emergency_minutes_for(block, scenario) * opened[block_id]
            )
            overtime = model.addVar(lb=0.0, name=f"over_{scenario_id}_{block_id}")
            idle = model.addVar(lb=0.0, name=f"idle_{scenario_id}_{block_id}")
            model.addCons(overtime >= load - to_float(block, "regular_minutes"), name=f"over_link_{scenario_id}_{block_id}")
            model.addCons(idle >= to_float(block, "regular_minutes") * opened[block_id] - load, name=f"idle_link_{scenario_id}_{block_id}")
            scenario_cost += float(config["overtime_cost_per_minute"]) * overtime
            scenario_cost += float(config["idle_cost_per_minute"]) * idle

        for (night, ward), capacity in data["recovery_capacity"].items():
            occupancy_terms = []
            for case_id, case in cases.items():
                if case["ward"] != ward:
                    continue
                for block_id, block in blocks.items():
                    if (case_id, block_id) not in x:
                        continue
                    day = to_int(block, "day")
                    if day <= night < day + to_int(case, "los_nights"):
                        occupancy_terms.append(x[(case_id, block_id)])
            emergency = 0.0
            if to_int(scenario, "emergency_ward_night") == night and scenario["emergency_ward"] == ward:
                emergency = to_float(scenario, "emergency_ward_beds")
            if occupancy_terms or emergency:
                overflow = model.addVar(lb=0.0, name=f"ward_over_{scenario_id}_{night}_{ward}")
                model.addCons(overflow >= quicksum(occupancy_terms) + emergency - capacity, name=f"ward_link_{scenario_id}_{night}_{ward}")
                scenario_cost += float(config["ward_overflow_cost_per_bed_night"]) * overflow

        for night, capacity in data["icu_capacity"].items():
            occupancy_terms = []
            for case_id, case in cases.items():
                if not flag(case, "icu_need"):
                    continue
                for block_id, block in blocks.items():
                    if (case_id, block_id) in x and to_int(block, "day") == night:
                        occupancy_terms.append(x[(case_id, block_id)])
            emergency = to_float(scenario, "emergency_icu_beds") if to_int(scenario, "emergency_icu_night") == night else 0.0
            if occupancy_terms or emergency:
                overflow = model.addVar(lb=0.0, name=f"icu_over_{scenario_id}_{night}")
                model.addCons(overflow >= quicksum(occupancy_terms) + emergency - capacity, name=f"icu_link_{scenario_id}_{night}")
                scenario_cost += float(config["icu_overflow_cost_per_bed_night"]) * overflow

        scenario_cost_exprs[scenario_id] = scenario_cost

    eta = model.addVar(lb=0.0, name="tail_eta")
    tail_excess = {}
    for scenario_id, scenario_cost in scenario_cost_exprs.items():
        tail_excess[scenario_id] = model.addVar(lb=0.0, name=f"tail_excess_{scenario_id}")
        model.addCons(tail_excess[scenario_id] >= scenario_cost - eta, name=f"tail_link_{scenario_id}")

    expected_cost = quicksum(to_float(scenarios[sid], "probability") * scenario_cost_exprs[sid] for sid in scenarios)
    tail_cost = eta + (1.0 / (1.0 - float(config["tail_risk_alpha"]))) * quicksum(
        to_float(scenarios[sid], "probability") * tail_excess[sid] for sid in scenarios
    )
    model.setObjective(first_stage + expected_cost + float(config["tail_risk_weight"]) * tail_cost, "minimize")
    model.optimize()

    status = str(model.getStatus())
    decisions: dict[str, str | None] = {}
    if model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible solution. status={status}")

    by_block: dict[str, list[str]] = defaultdict(list)
    for case_id in cases:
        chosen_block = None
        for block_id in blocks:
            var = x.get((case_id, block_id))
            if var is not None and model.getVal(var) > 0.5:
                chosen_block = block_id
                break
        decisions[case_id] = chosen_block
        if chosen_block is not None:
            by_block[chosen_block].append(case_id)

    sequences: dict[str, int] = {}
    for block_id, case_ids in by_block.items():
        ordered = sorted(
            case_ids,
            key=lambda case_id: (
                flag(cases[case_id], "infection_flag"),
                to_int(cases[case_id], "due_day"),
                -to_float(cases[case_id], "priority_weight"),
                case_id,
            ),
        )
        for index, case_id in enumerate(ordered, start=1):
            sequences[case_id] = index

    starts = generate_start_times(data, decisions, sequences)
    summary = {
        "status": status,
        "objective": float(model.getObjVal()),
        "best_bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "solving_time": float(model.getSolvingTime()),
    }
    return decisions, sequences, starts, summary


def generate_start_times(
    data: dict,
    decisions: dict[str, str | None],
    sequences: dict[str, int],
) -> dict[str, int]:
    config = data["config"]
    cases = data["cases"]
    blocks = data["blocks"]
    by_block: dict[str, list[str]] = defaultdict(list)
    for case_id, block_id in decisions.items():
        if block_id is not None:
            by_block[block_id].append(case_id)

    starts: dict[str, int] = {}
    surgeon_intervals: dict[tuple[str, int], list[tuple[float, float, str]]] = defaultdict(list)
    equipment_intervals: dict[tuple[str, int], list[tuple[float, float, str]]] = defaultdict(list)
    for block_id in sorted(blocks, key=lambda bid: (to_int(blocks[bid], "day"), blocks[bid]["room"], bid)):
        case_ids = by_block.get(block_id, [])
        if not case_ids:
            continue
        block = blocks[block_id]
        day = to_int(block, "day")
        current = float(config["first_case_setup_minutes"])
        ordered = sorted(case_ids, key=lambda case_id: (sequences[case_id], case_id))
        for case_id in ordered:
            case = cases[case_id]
            duration = to_float(case, "expected_duration_min")
            pool = data["equipment_pools"][case["equipment_pool"]]
            equipment_duration = duration + to_float(pool, "turnaround_minutes")
            start = current
            key = (case["primary_surgeon"], day)
            equipment_key = (case["equipment_pool"], day)
            moved = True
            while moved:
                moved = False
                for left, right, _ in sorted(surgeon_intervals[key]):
                    if intervals_overlap((start, start + duration), (left, right)):
                        start = right
                        moved = True
                pool_units = to_int(pool, "units")
                while True:
                    overlapping = [
                        (left, right)
                        for left, right, _ in equipment_intervals[equipment_key]
                        if intervals_overlap((start, start + equipment_duration), (left, right))
                    ]
                    if len(overlapping) < pool_units:
                        break
                    start = min(right for _, right in overlapping)
                    moved = True
            starts[case_id] = int(round(start))
            surgeon_intervals[key].append((start, start + duration, case_id))
            equipment_intervals[equipment_key].append((start, start + equipment_duration, case_id))
            current = start + duration + float(config["turnover_minutes"])
    return starts


def write_solution(path: Path, decisions: dict[str, str | None], sequences: dict[str, int], starts: dict[str, int]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.writer(fobj)
        writer.writerow(["row_type", "case_id", "block_id", "sequence", "start_minute", "decision"])
        for case_id in sorted(decisions):
            block_id = decisions[case_id]
            if block_id is None:
                writer.writerow(["case", case_id, "", "", "", "defer"])
            else:
                writer.writerow(["case", case_id, block_id, sequences[case_id], starts[case_id], "schedule"])


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/stochastic_surgery_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    decisions, sequences, starts, summary = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    write_solution(args.output, decisions, sequences, starts)
    evaluation = validate_and_score(args.output, args.env_dir)
    print(json.dumps({"solver": summary, "evaluation": evaluation}, indent=2, sort_keys=True))
    if not evaluation.get("feasible"):
        raise SystemExit(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

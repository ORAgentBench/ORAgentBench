#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import REQUIRED_COLUMNS, duration_and_rates, evaluate, load_data, parse_solution


ENV_NAME = "steel_scc_ladle_energy_reschedule"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")


def eligible_machines(data: dict[str, Any], heat: dict[str, Any], stage: str) -> list[str]:
    if stage == "CC":
        return [str(heat["caster_id"])]
    result = []
    for machine_id, machine in data["machines"].items():
        if machine["stage"] != stage:
            continue
        if heat["grade_family"] not in set(str(machine["eligible_families"]).split("|")):
            continue
        if not (float(machine["min_width_mm"]) <= float(heat["width_mm"]) <= float(machine["max_width_mm"])):
            continue
        result.append(machine_id)
    return sorted(result)


def fixed_assignments(data: dict[str, Any], params: dict[str, Any]) -> tuple[dict[tuple[str, str], str], dict[str, str]]:
    machine_assignment: dict[tuple[str, str], str] = {}
    ladle_assignment: dict[str, str] = {}
    ladle_pools: dict[str, list[str]] = defaultdict(list)
    for ladle_id, ladle in data["ladles"].items():
        # The oracle avoids planned-maintenance ladles; agents may still use them
        # if they time the service windows correctly.
        if ladle["maintenance_start_min"] != "":
            continue
        ladle_pools[str(ladle["ladle_family"])].append(ladle_id)
    for pool in ladle_pools.values():
        pool.sort()

    heats_sorted = sorted(data["heats"].items(), key=lambda item: (item[1]["caster_id"], item[1]["cast_id"], int(item[1]["cast_sequence"])))
    family_offsets: dict[str, int] = defaultdict(int)
    for idx, (heat_id, heat) in enumerate(heats_sorted):
        pool = ladle_pools[str(heat["ladle_family"])]
        offset = family_offsets[str(heat["ladle_family"])]
        ladle_key = (
            int(params["ladle_index_weight"]) * idx
            + int(params["ladle_family_weight"]) * offset
            + int(params["ladle_sequence_weight"]) * int(heat["cast_sequence"])
            + int(params["ladle_offset"])
        )
        ladle_assignment[heat_id] = pool[ladle_key % len(pool)]
        family_offsets[str(heat["ladle_family"])] += 1
        for step in data["route_steps"][heat["route_id"]]:
            stage = str(step["stage"])
            choices = eligible_machines(data, heat, stage)
            if stage == "BOF":
                choice_index = (
                    idx * int(params["bof_index_weight"])
                    + int(heat["cast_sequence"]) * int(params["bof_sequence_weight"])
                    + int(params["bof_offset"])
                ) % len(choices)
            elif stage == "LF":
                choice_index = (
                    idx // 2
                    + int(heat["cast_sequence"])
                    + int(params["lf_offset"])
                ) % len(choices)
            elif stage == "RH":
                choice_index = (
                    idx
                    + int(heat["cast_sequence"]) * int(params["rh_sequence_weight"])
                    + int(params["rh_offset"])
                ) % len(choices)
            else:
                choice_index = 0
            machine_assignment[(heat_id, stage)] = choices[choice_index]
    return machine_assignment, ladle_assignment


def adjusted_start_for_bucket_resources(
    start: int,
    scenario_id: str,
    stage: str,
    grade_family: str,
    data: dict[str, Any],
    crane_usage: dict[tuple[str, int], float],
    alloy_usage: dict[tuple[str, int], float],
    lab_usage: dict[tuple[str, int], float],
) -> int:
    bucket_len = int(data["config"]["time_bucket_min"])
    crane_need = float(data["crane_req"].get(stage, 0.0))
    req = data["secondary_req"].get((stage, grade_family), {})
    alloy_need = float(req.get("alloy_crew_minutes", 0.0))
    lab_need = float(req.get("lab_minutes", 0.0))
    candidate = start
    while True:
        bucket = candidate // bucket_len
        if bucket >= len(data["slots"]):
            return candidate
        crane_cap = float(data["slots"][bucket]["max_crane_minutes"])
        secondary_slot = data["secondary_slots"][bucket]
        alloy_cap = float(secondary_slot["max_alloy_crew_minutes"])
        lab_cap = float(secondary_slot["max_lab_minutes"])
        if (
            crane_usage[(scenario_id, bucket)] + crane_need <= crane_cap + 1e-7
            and alloy_usage[(scenario_id, bucket)] + alloy_need <= alloy_cap + 1e-7
            and lab_usage[(scenario_id, bucket)] + lab_need <= lab_cap + 1e-7
        ):
            crane_usage[(scenario_id, bucket)] += crane_need
            alloy_usage[(scenario_id, bucket)] += alloy_need
            lab_usage[(scenario_id, bucket)] += lab_need
            return candidate
        candidate = (bucket + 1) * bucket_len


def op_duration_for_candidate(
    data: dict[str, Any],
    scenario_id: str,
    heat_id: str,
    stage: str,
    machine_id: str,
    ladle_id: str,
    start: int,
    oxygen_mode: str,
) -> int:
    op = {
        "scenario_id": scenario_id,
        "heat_id": heat_id,
        "stage": stage,
        "machine_id": machine_id,
        "ladle_id": ladle_id,
        "start": start,
        "oxygen_mode": oxygen_mode,
    }
    return duration_and_rates(op, data)[0]


def candidate_parameters() -> list[dict[str, Any]]:
    params: list[dict[str, Any]] = []
    cutback_sets = [
        frozenset(),
        frozenset({2, 5}),
    ]
    # Focus the search on the assignment patterns that actually improved the
    # SCC instance in calibration: BOF index-weighted spreading, family-cycled
    # ladles, and no unnecessary oxygen cutback unless it beats the score.
    for ladle_offset in range(4):
        for ladle_index_weight in (0, 1):
            for bof_index_weight in (2, 4):
                for bof_sequence_weight in (0, 1):
                    for bof_offset in range(3):
                        for lf_offset in range(2):
                            for rh_offset in range(2):
                                for rh_sequence_weight in (1, 2):
                                    for cutback_sequences in cutback_sets:
                                        params.append(
                                            {
                                                "ladle_offset": ladle_offset,
                                                "ladle_index_weight": ladle_index_weight,
                                                "ladle_family_weight": 1,
                                                "ladle_sequence_weight": 0,
                                                "bof_offset": bof_offset,
                                                "bof_index_weight": bof_index_weight,
                                                "bof_sequence_weight": bof_sequence_weight,
                                                "lf_offset": lf_offset,
                                                "rh_offset": rh_offset,
                                                "rh_sequence_weight": rh_sequence_weight,
                                                "cutback_sequences": cutback_sequences,
                                            }
                                        )
    # Keep the formerly validated incumbent first for stable diagnostics.
    baseline = {
        "ladle_offset": 0,
        "ladle_index_weight": 1,
        "ladle_family_weight": 0,
        "ladle_sequence_weight": 0,
        "bof_offset": 1,
        "bof_index_weight": 1,
        "bof_sequence_weight": 1,
        "lf_offset": 0,
        "rh_offset": 0,
        "rh_sequence_weight": 1,
        "cutback_sequences": frozenset(),
    }
    params.insert(0, baseline)
    return params


def build_schedule(data: dict[str, Any], params: dict[str, Any]) -> list[dict[str, Any]]:
    machine_assignment, ladle_assignment = fixed_assignments(data, params)
    rows: list[dict[str, Any]] = []
    cast_order = sorted(data["casts"].items(), key=lambda item: (item[1]["target_start_min"], item[0]))

    for scenario_id in data["scenarios"]:
        machine_avail = {machine_id: float(machine["ready_min"]) for machine_id, machine in data["machines"].items()}
        machine_last_family: dict[str, str] = {}
        ladle_avail = {ladle_id: float(ladle["ready_min"]) for ladle_id, ladle in data["ladles"].items()}
        caster_prev_finish: dict[str, float] = defaultdict(float)
        caster_prev_family: dict[str, str] = {}
        cast_prev_finish: dict[str, float] = {}
        crane_usage: dict[tuple[str, int], float] = defaultdict(float)
        alloy_usage: dict[tuple[str, int], float] = defaultdict(float)
        lab_usage: dict[tuple[str, int], float] = defaultdict(float)

        for cast_id, cast in cast_order:
            heat_ids = sorted(
                [hid for hid, heat in data["heats"].items() if heat["cast_id"] == cast_id],
                key=lambda hid: int(data["heats"][hid]["cast_sequence"]),
            )
            for heat_id in heat_ids:
                heat = data["heats"][heat_id]
                ladle_id = ladle_assignment[heat_id]
                route_steps = data["route_steps"][heat["route_id"]]
                previous_stage = None
                previous_finish = None
                scheduled_non_cc: dict[str, tuple[int, int]] = {}
                for step in route_steps:
                    stage = str(step["stage"])
                    if stage == "CC":
                        continue
                    machine_id = machine_assignment[(heat_id, stage)]
                    setup = 0.0
                    if machine_id in machine_last_family:
                        setup = float(data["transitions"].get((stage, machine_last_family[machine_id], heat["grade_family"]), 0.0))
                    release = float(heat["release_min"]) + data["heat_delays"].get((scenario_id, heat_id), 0)
                    earliest = max(machine_avail[machine_id] + setup, ladle_avail[ladle_id], release)
                    if previous_stage is not None and previous_finish is not None:
                        transfer = float(data["config"]["min_transfer_min"].get(f"{previous_stage}:{stage}", 0))
                        earliest = max(earliest, previous_finish + transfer)
                    oxygen_mode = "normal"
                    if (
                        scenario_id == "OXYGEN_TIGHT"
                        and stage == "BOF"
                        and int(heat["cast_sequence"]) in params["cutback_sequences"]
                    ):
                        oxygen_mode = "cutback"
                    start = adjusted_start_for_bucket_resources(
                        int(math.ceil(earliest)),
                        scenario_id,
                        stage,
                        str(heat["grade_family"]),
                        data,
                        crane_usage,
                        alloy_usage,
                        lab_usage,
                    )
                    duration = op_duration_for_candidate(data, scenario_id, heat_id, stage, machine_id, ladle_id, start, oxygen_mode)
                    finish = start + duration
                    rows.append({
                        "row_type": "operation",
                        "scenario_id": scenario_id,
                        "heat_id": heat_id,
                        "stage": stage,
                        "machine_id": machine_id,
                        "start_min": start,
                        "ladle_id": ladle_id,
                        "cast_id": heat["cast_id"],
                        "caster_id": heat["caster_id"],
                        "oxygen_mode": oxygen_mode,
                        "notes": "reference_multistart_dispatch_repair",
                    })
                    machine_avail[machine_id] = finish
                    machine_last_family[machine_id] = str(heat["grade_family"])
                    previous_stage = stage
                    previous_finish = finish
                    scheduled_non_cc[stage] = (start, finish)

                stage = "CC"
                machine_id = machine_assignment[(heat_id, stage)]
                setup = 0.0
                if machine_id in caster_prev_family:
                    setup = float(data["transitions"].get((stage, caster_prev_family[machine_id], heat["grade_family"]), 0.0))
                final_refining_stage = str(route_steps[-2]["stage"])
                refining_finish = scheduled_non_cc[final_refining_stage][1]
                transfer = float(data["config"]["min_transfer_min"].get(f"{final_refining_stage}:CC", 0))
                earliest = max(refining_finish + transfer, machine_avail[machine_id] + setup)
                if cast_id in cast_prev_finish:
                    earliest = max(earliest, cast_prev_finish[cast_id] + float(cast["target_gap_min"]))
                else:
                    earliest = max(earliest, float(cast["target_start_min"]))
                start = adjusted_start_for_bucket_resources(
                    int(math.ceil(earliest)),
                    scenario_id,
                    stage,
                    str(heat["grade_family"]),
                    data,
                    crane_usage,
                    alloy_usage,
                    lab_usage,
                )
                duration = op_duration_for_candidate(data, scenario_id, heat_id, stage, machine_id, ladle_id, start, "normal")
                finish = start + duration
                rows.append({
                    "row_type": "operation",
                    "scenario_id": scenario_id,
                    "heat_id": heat_id,
                    "stage": stage,
                    "machine_id": machine_id,
                    "start_min": start,
                    "ladle_id": ladle_id,
                    "cast_id": heat["cast_id"],
                    "caster_id": heat["caster_id"],
                    "oxygen_mode": "normal",
                    "notes": "reference_multistart_dispatch_repair",
                })
                machine_avail[machine_id] = finish
                caster_prev_finish[machine_id] = finish
                caster_prev_family[machine_id] = str(heat["grade_family"])
                cast_prev_finish[cast_id] = finish
                ladle_avail[ladle_id] = finish + float(data["ladles"][ladle_id]["cleanout_min"])

    return rows


def evaluate_rows(rows: list[dict[str, Any]], data: dict[str, Any]) -> dict[str, Any]:
    ops: dict[tuple[str, str, str], dict[str, Any]] = {}
    errors: list[str] = []
    for line_no, row in enumerate(rows, start=2):
        key = (row["scenario_id"], row["heat_id"], row["stage"])
        if key in ops:
            errors.append(f"Line {line_no}: duplicate operation for {row['scenario_id']}/{row['heat_id']}/{row['stage']}")
            continue
        ops[key] = {
            "scenario_id": row["scenario_id"],
            "heat_id": row["heat_id"],
            "stage": row["stage"],
            "machine_id": row["machine_id"],
            "start": int(row["start_min"]),
            "ladle_id": row["ladle_id"],
            "cast_id": row["cast_id"],
            "caster_id": row["caster_id"],
            "oxygen_mode": row["oxygen_mode"],
            "line_no": line_no,
        }
    for scenario_id in data["scenarios"]:
        for heat_id, heat in data["heats"].items():
            for step in data["route_steps"][heat["route_id"]]:
                key = (scenario_id, heat_id, step["stage"])
                if key not in ops:
                    errors.append(f"Missing operation row for {scenario_id}/{heat_id}/{step['stage']}")
    if errors:
        return {"feasible": False, "errors": errors, "objective": None, "error_count": len(errors)}
    return evaluate(ops, data)


def best_schedule(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    best_rows: list[dict[str, Any]] = []
    best_eval: dict[str, Any] = {"feasible": False, "objective": None}
    best_params: dict[str, Any] = {}
    for params in candidate_parameters():
        candidate_rows = build_schedule(data, params)
        evaluation = evaluate_rows(candidate_rows, data)
        objective = evaluation.get("objective")
        if (
            evaluation.get("feasible")
            and objective is not None
            and (
                not best_eval.get("feasible")
                or float(objective) < float(best_eval["objective"])
            )
        ):
            best_rows = candidate_rows
            best_eval = evaluation
            best_params = dict(params)
    return best_rows, best_eval, best_params


def write_solution(rows: list[dict[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: row.get(col, "") for col in REQUIRED_COLUMNS})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/steel_scc_ladle_energy_reschedule_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    data = load_data(args.env_dir)
    rows, evaluation, best_params = best_schedule(data)
    if not rows:
        rows = build_schedule(data, candidate_parameters()[0])
        evaluation = evaluate_rows(rows, data)
        best_params = candidate_parameters()[0]
    write_solution(rows, args.output)
    cleaned_params = {
        key: sorted(value) if isinstance(value, frozenset) else value
        for key, value in best_params.items()
    }
    payload = {
        "status": "heuristic_feasible" if evaluation.get("feasible") else "heuristic_infeasible",
        "solution_path": str(args.output),
        "objective": evaluation.get("objective"),
        "best_bound": None,
        "time_limit_seconds": args.time_limit,
        "mip_gap": args.mip_gap,
        "row_count": len(rows),
        "evaluation_error_count": evaluation.get("error_count"),
        "candidate_count": len(candidate_parameters()),
        "best_parameters": cleaned_params,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if evaluation.get("feasible") else 2


if __name__ == "__main__":
    raise SystemExit(main())

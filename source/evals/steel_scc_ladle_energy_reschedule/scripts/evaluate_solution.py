#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "steel_scc_ladle_energy_reschedule"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = [
    "row_type",
    "scenario_id",
    "heat_id",
    "stage",
    "machine_id",
    "start_min",
    "ladle_id",
    "cast_id",
    "caster_id",
    "oxygen_mode",
    "notes",
]
EPS = 1e-7


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def coerce(row: dict[str, str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in row.items():
        text = "" if value is None else value.strip()
        if text == "":
            out[key] = ""
            continue
        try:
            number = float(text)
            out[key] = int(round(number)) if abs(number - round(number)) < EPS else number
        except ValueError:
            out[key] = text
    return out


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    heats = {row["heat_id"]: coerce(row) for row in read_csv(data_dir / "heats.csv")}
    casts = {row["cast_id"]: coerce(row) for row in read_csv(data_dir / "casts.csv")}
    machines = {row["machine_id"]: coerce(row) for row in read_csv(data_dir / "machines.csv")}
    ladles = {row["ladle_id"]: coerce(row) for row in read_csv(data_dir / "ladles.csv")}
    scenarios = {row["scenario_id"]: coerce(row) for row in read_csv(data_dir / "scenarios.csv")}
    route_steps: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in read_csv(data_dir / "route_steps.csv"):
        step = coerce(row)
        route_steps[str(step["route_id"])].append(step)
    for steps in route_steps.values():
        steps.sort(key=lambda item: int(item["step_no"]))
    transitions = {
        (row["stage"], row["from_family"], row["to_family"]): float(row["setup_min"])
        for row in read_csv(data_dir / "transition_rules.csv")
    }
    compatibility = {
        (row["ladle_family"], row["grade_family"]): int(float(row["allowed"]))
        for row in read_csv(data_dir / "ladle_grade_compatibility.csv")
    }
    stage_mult = {
        (row["scenario_id"], row["stage"]): coerce(row)
        for row in read_csv(data_dir / "scenario_stage_multipliers.csv")
    }
    heat_delays = {
        (row["scenario_id"], row["heat_id"]): int(float(row["release_delay_min"]))
        for row in read_csv(data_dir / "scenario_heat_delays.csv")
    }
    slots = [coerce(row) for row in read_csv(data_dir / "oxygen_energy_slots.csv")]
    crane_req = {row["stage"]: float(row["crane_minutes"]) for row in read_csv(data_dir / "crane_requirements.csv")}
    secondary_slots = [coerce(row) for row in read_csv(data_dir / "secondary_resource_slots.csv")]
    secondary_req = {
        (row["stage"], row["grade_family"]): coerce(row)
        for row in read_csv(data_dir / "secondary_resource_requirements.csv")
    }
    return {
        "config": config,
        "heats": heats,
        "casts": casts,
        "machines": machines,
        "ladles": ladles,
        "scenarios": scenarios,
        "route_steps": dict(route_steps),
        "transitions": transitions,
        "compatibility": compatibility,
        "stage_mult": stage_mult,
        "heat_delays": heat_delays,
        "slots": slots,
        "crane_req": crane_req,
        "secondary_slots": secondary_slots,
        "secondary_req": secondary_req,
    }


def parse_int(text: str, field: str, line_no: int, errors: list[str], minimum: int = 0) -> int | None:
    try:
        value_float = float(text)
        value = int(round(value_float))
    except Exception:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    if abs(value_float - value) > EPS or value < minimum:
        errors.append(f"Line {line_no}: {field} must be an integer >= {minimum}")
        return None
    return value


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[dict[tuple[str, str, str], dict[str, Any]], list[str]]:
    errors: list[str] = []
    ops: dict[tuple[str, str, str], dict[str, Any]] = {}
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError as exc:
        return {}, [f"Could not open solution: {exc}"]
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            if row_type != "operation":
                errors.append(f"Line {line_no}: row_type must be operation")
                continue
            scenario_id = (row.get("scenario_id") or "").strip()
            heat_id = (row.get("heat_id") or "").strip()
            stage = (row.get("stage") or "").strip()
            machine_id = (row.get("machine_id") or "").strip()
            ladle_id = (row.get("ladle_id") or "").strip()
            cast_id = (row.get("cast_id") or "").strip()
            caster_id = (row.get("caster_id") or "").strip()
            oxygen_mode = (row.get("oxygen_mode") or "").strip().lower()
            if scenario_id not in data["scenarios"]:
                errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                continue
            if heat_id not in data["heats"]:
                errors.append(f"Line {line_no}: unknown heat_id {heat_id}")
                continue
            if machine_id not in data["machines"]:
                errors.append(f"Line {line_no}: unknown machine_id {machine_id}")
                continue
            if ladle_id not in data["ladles"]:
                errors.append(f"Line {line_no}: unknown ladle_id {ladle_id}")
                continue
            heat = data["heats"][heat_id]
            if cast_id != heat["cast_id"] or caster_id != heat["caster_id"]:
                errors.append(f"Line {line_no}: cast_id/caster_id do not match heat {heat_id}")
                continue
            start = parse_int((row.get("start_min") or "").strip(), "start_min", line_no, errors)
            if start is None:
                continue
            route_stages = [step["stage"] for step in data["route_steps"][heat["route_id"]]]
            if stage not in route_stages:
                errors.append(f"Line {line_no}: stage {stage} is not in route for heat {heat_id}")
                continue
            if oxygen_mode not in {"normal", "cutback"}:
                errors.append(f"Line {line_no}: oxygen_mode must be normal or cutback")
                continue
            if oxygen_mode == "cutback" and stage != "BOF":
                errors.append(f"Line {line_no}: cutback oxygen_mode is only allowed on BOF operations")
                continue
            key = (scenario_id, heat_id, stage)
            if key in ops:
                errors.append(f"Line {line_no}: duplicate operation for {scenario_id}/{heat_id}/{stage}")
                continue
            ops[key] = {
                "scenario_id": scenario_id,
                "heat_id": heat_id,
                "stage": stage,
                "machine_id": machine_id,
                "start": start,
                "ladle_id": ladle_id,
                "cast_id": cast_id,
                "caster_id": caster_id,
                "oxygen_mode": oxygen_mode,
                "line_no": line_no,
            }
    for scenario_id in data["scenarios"]:
        for heat_id, heat in data["heats"].items():
            for step in data["route_steps"][heat["route_id"]]:
                key = (scenario_id, heat_id, step["stage"])
                if key not in ops:
                    errors.append(f"Missing operation row for {scenario_id}/{heat_id}/{step['stage']}")
    return ops, errors


def duration_and_rates(op: dict[str, Any], data: dict[str, Any]) -> tuple[int, float, float]:
    heat = data["heats"][op["heat_id"]]
    step = next(item for item in data["route_steps"][heat["route_id"]] if item["stage"] == op["stage"])
    mult = data["stage_mult"][(op["scenario_id"], op["stage"])]
    weight_factor = 0.88 + float(heat["weight_tonnes"]) / 500.0
    duration = float(step["base_duration_min"]) * float(mult["duration_multiplier"]) * weight_factor
    oxygen_rate = float(step["oxygen_tonnes_per_min"]) * float(mult["oxygen_multiplier"]) * weight_factor
    if op["oxygen_mode"] == "cutback" and op["stage"] == "BOF":
        duration += 8.0
        oxygen_rate *= 0.90
    return int(math.ceil(duration)), oxygen_rate, float(step["mw_load"])


def slot_overlap(start: float, end: float, slot: dict[str, Any]) -> float:
    overlap = min(end, float(slot["end_min"])) - max(start, float(slot["start_min"]))
    return max(0.0, overlap)


def add_bucket_usage(
    usage: dict[tuple[str, int], float],
    scenario_id: str,
    start: float,
    duration: float,
    rate: float,
    slots: list[dict[str, Any]],
) -> None:
    end = start + duration
    for index, slot in enumerate(slots):
        overlap = slot_overlap(start, end, slot)
        if overlap > EPS:
            usage[(scenario_id, index)] += overlap * rate


def evaluate(ops: dict[tuple[str, str, str], dict[str, Any]], data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    diagnostics: dict[str, float] = defaultdict(float)
    assignment_signature: dict[tuple[str, str], tuple[str, str]] = {}
    scenario_scores: dict[str, float] = defaultdict(float)
    oxygen_usage: dict[tuple[str, int], float] = defaultdict(float)
    energy_usage: dict[tuple[str, int], float] = defaultdict(float)
    crane_usage: dict[tuple[str, int], float] = defaultdict(float)
    alloy_usage: dict[tuple[str, int], float] = defaultdict(float)
    lab_usage: dict[tuple[str, int], float] = defaultdict(float)
    preheat_usage: dict[tuple[str, int], float] = defaultdict(float)
    intervals_by_machine: dict[tuple[str, str], list[tuple[float, float, str, str]]] = defaultdict(list)
    ladle_intervals: dict[tuple[str, str], list[tuple[float, float, str]]] = defaultdict(list)

    op_info: dict[tuple[str, str, str], dict[str, Any]] = {}
    for key, op in ops.items():
        heat = data["heats"][op["heat_id"]]
        machine = data["machines"][op["machine_id"]]
        ladle = data["ladles"][op["ladle_id"]]
        duration, oxygen_rate, mw_load = duration_and_rates(op, data)
        finish = op["start"] + duration
        op_info[key] = {**op, "duration": duration, "finish": finish, "oxygen_rate": oxygen_rate, "mw_load": mw_load}

        if machine["stage"] != op["stage"]:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}/{op['stage']}: machine {op['machine_id']} has wrong stage")
        eligible = set(str(machine["eligible_families"]).split("|"))
        if heat["grade_family"] not in eligible:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}/{op['stage']}: machine {op['machine_id']} not eligible for grade family")
        if not (float(machine["min_width_mm"]) <= float(heat["width_mm"]) <= float(machine["max_width_mm"])):
            errors.append(f"{op['scenario_id']}/{op['heat_id']}/{op['stage']}: machine width range violated")
        release = float(heat["release_min"]) + data["heat_delays"].get((op["scenario_id"], op["heat_id"]), 0)
        if op["stage"] == "BOF" and op["start"] + EPS < max(release, float(machine["ready_min"])):
            errors.append(f"{op['scenario_id']}/{op['heat_id']}: BOF starts before heat release or machine ready")
        if op["stage"] != "BOF" and op["start"] + EPS < float(machine["ready_min"]):
            errors.append(f"{op['scenario_id']}/{op['heat_id']}/{op['stage']}: starts before machine ready")
        if op["stage"] == "CC" and op["machine_id"] != heat["caster_id"]:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}: casting machine must match assigned caster")
        if float(heat["weight_tonnes"]) > float(ladle["capacity_tonnes"]) + EPS:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}: ladle capacity violated")
        if ladle["ladle_family"] != heat["ladle_family"]:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}: ladle family does not match required family")
        if data["compatibility"].get((ladle["ladle_family"], heat["grade_family"]), 0) != 1:
            errors.append(f"{op['scenario_id']}/{op['heat_id']}: ladle grade compatibility violated")

        sig_key = (op["heat_id"], op["stage"])
        sig = (op["machine_id"], op["ladle_id"])
        if sig_key in assignment_signature and assignment_signature[sig_key] != sig:
            errors.append(f"{op['heat_id']}/{op['stage']}: machine and ladle assignment must be consistent across scenarios")
        assignment_signature.setdefault(sig_key, sig)

        intervals_by_machine[(op["scenario_id"], op["machine_id"])].append((op["start"], finish, op["heat_id"], heat["grade_family"]))
        add_bucket_usage(oxygen_usage, op["scenario_id"], op["start"], duration, oxygen_rate, data["slots"])
        add_bucket_usage(energy_usage, op["scenario_id"], op["start"], duration, mw_load / 60.0, data["slots"])
        if op["stage"] in data["crane_req"]:
            bucket = int(op["start"] // int(data["config"]["time_bucket_min"]))
            crane_usage[(op["scenario_id"], bucket)] += data["crane_req"][op["stage"]]
        req = data["secondary_req"].get((op["stage"], heat["grade_family"]))
        if req:
            bucket = int(op["start"] // int(data["config"]["time_bucket_min"]))
            alloy_usage[(op["scenario_id"], bucket)] += float(req["alloy_crew_minutes"])
            lab_usage[(op["scenario_id"], bucket)] += float(req["lab_minutes"])
        if op["oxygen_mode"] == "cutback":
            scenario_scores[op["scenario_id"]] += float(data["config"]["cutback_penalty"])
            diagnostics["cutback_count"] += 1

    for scenario_id in data["scenarios"]:
        for heat_id, heat in data["heats"].items():
            steps = data["route_steps"][heat["route_id"]]
            heat_ladles = {
                op_info[(scenario_id, heat_id, step["stage"])]["ladle_id"]
                for step in steps
                if (scenario_id, heat_id, step["stage"]) in op_info
            }
            if len(heat_ladles) > 1:
                errors.append(f"{scenario_id}/{heat_id}: all stages must use the same ladle")
            for prev, nxt in zip(steps, steps[1:]):
                a = op_info.get((scenario_id, heat_id, prev["stage"]))
                b = op_info.get((scenario_id, heat_id, nxt["stage"]))
                if not a or not b:
                    continue
                transfer_key = f"{prev['stage']}:{nxt['stage']}"
                min_transfer = float(data["config"]["min_transfer_min"].get(transfer_key, 0))
                if b["start"] + EPS < a["finish"] + min_transfer:
                    errors.append(f"{scenario_id}/{heat_id}: {nxt['stage']} starts before transfer from {prev['stage']} is complete")
                wait = max(0.0, b["start"] - a["finish"])
                scenario_scores[scenario_id] += wait * float(heat["temp_drop_c_per_min"]) * float(data["config"]["temperature_loss_penalty_per_c"])
            last_refining = steps[-2]["stage"]
            ref_op = op_info.get((scenario_id, heat_id, last_refining))
            cc_op = op_info.get((scenario_id, heat_id, "CC"))
            if ref_op and cc_op:
                wait_to_cast = cc_op["start"] - ref_op["finish"]
                if wait_to_cast > float(data["config"]["max_wait_to_cast_min"]) + EPS:
                    errors.append(f"{scenario_id}/{heat_id}: wait from final refining to casting exceeds temperature window")
                tardiness = max(0.0, cc_op["finish"] - float(heat["due_min"]))
                scenario_scores[scenario_id] += tardiness * float(heat["priority"]) * float(data["config"]["tardiness_penalty_per_priority_min"])
                diagnostics["weighted_tardiness"] += tardiness * float(heat["priority"])
                first = op_info.get((scenario_id, heat_id, steps[0]["stage"]))
                if first:
                    cleanout = float(data["ladles"][cc_op["ladle_id"]]["cleanout_min"])
                    ladle_intervals[(scenario_id, cc_op["ladle_id"])].append((first["start"], cc_op["finish"] + cleanout, heat_id))

    for (scenario_id, machine_id), intervals in intervals_by_machine.items():
        intervals.sort()
        for first, second in zip(intervals, intervals[1:]):
            setup = data["transitions"].get((data["machines"][machine_id]["stage"], first[3], second[3]), 0.0)
            if second[0] + EPS < first[1] + setup:
                errors.append(f"{scenario_id}/{machine_id}: {first[2]} and {second[2]} overlap or miss setup time")

    for (scenario_id, ladle_id), intervals in ladle_intervals.items():
        intervals.sort()
        ladle = data["ladles"][ladle_id]
        previous_available = float(ladle["ready_min"])
        for start, end, heat_id in intervals:
            if start + EPS < float(ladle["ready_min"]):
                errors.append(f"{scenario_id}/{heat_id}: ladle {ladle_id} used before ready time")
            if ladle["maintenance_start_min"] != "":
                maint_start = float(ladle["maintenance_start_min"])
                maint_end = float(ladle["maintenance_end_min"])
                if max(start, maint_start) + EPS < min(end, maint_end):
                    errors.append(f"{scenario_id}/{heat_id}: ladle {ladle_id} overlaps maintenance window")
            idle_gap = max(0.0, start - previous_available)
            hot_idle = float(data["config"]["max_hot_idle_before_preheat_min"])
            if idle_gap > hot_idle + EPS:
                preheat = float(data["config"]["base_ladle_preheat_min"]) + (idle_gap - hot_idle) * float(data["config"]["extra_preheat_per_idle_min"])
                bucket = max(0, int((start - int(data["config"]["time_bucket_min"])) // int(data["config"]["time_bucket_min"])))
                preheat_usage[(scenario_id, bucket)] += preheat
                scenario_scores[scenario_id] += preheat * float(data["config"]["ladle_preheat_penalty_per_min"])
                diagnostics["ladle_preheat_minutes"] += preheat
            previous_available = end
        for first, second in zip(intervals, intervals[1:]):
            if second[0] + EPS < first[1]:
                errors.append(f"{scenario_id}/{ladle_id}: {first[2]} and {second[2]} ladle service windows overlap")

    for scenario_id in data["scenarios"]:
        for cast_id, cast in data["casts"].items():
            heat_ids = sorted(
                [hid for hid, heat in data["heats"].items() if heat["cast_id"] == cast_id],
                key=lambda hid: int(data["heats"][hid]["cast_sequence"]),
            )
            cc_ops = [op_info.get((scenario_id, hid, "CC")) for hid in heat_ids]
            if any(op is None for op in cc_ops):
                continue
            assert all(op is not None for op in cc_ops)
            first_start = cc_ops[0]["start"]
            if first_start + EPS < float(cast["target_start_min"]) or first_start > float(cast["latest_start_min"]) + EPS:
                errors.append(f"{scenario_id}/{cast_id}: first cast start outside target window")
            for prev, nxt in zip(cc_ops, cc_ops[1:]):
                gap = nxt["start"] - prev["finish"]
                if gap < -EPS:
                    errors.append(f"{scenario_id}/{cast_id}: casting sequence overlaps")
                if gap > float(cast["max_gap_min"]) + EPS:
                    errors.append(f"{scenario_id}/{cast_id}: casting break exceeds maximum gap")
                    scenario_scores[scenario_id] += (gap - float(cast["max_gap_min"])) * float(data["config"]["caster_break_penalty_per_min"])
                scenario_scores[scenario_id] += abs(gap - float(cast["target_gap_min"])) * 4.0

    for (scenario_id, slot_index), crane_minutes in crane_usage.items():
        if 0 <= slot_index < len(data["slots"]):
            cap = float(data["slots"][slot_index]["max_crane_minutes"])
            if crane_minutes > cap + EPS:
                errors.append(f"{scenario_id}/slot {slot_index}: crane bucket capacity exceeded")

    for scenario_id in data["scenarios"]:
        for index, slot in enumerate(data["secondary_slots"]):
            if alloy_usage[(scenario_id, index)] > float(slot["max_alloy_crew_minutes"]) + EPS:
                errors.append(f"{scenario_id}/slot {index}: alloy crew bucket capacity exceeded")
            if lab_usage[(scenario_id, index)] > float(slot["max_lab_minutes"]) + EPS:
                errors.append(f"{scenario_id}/slot {index}: lab bucket capacity exceeded")
            if preheat_usage[(scenario_id, index)] > float(slot["max_ladle_preheat_minutes"]) + EPS:
                errors.append(f"{scenario_id}/slot {index}: ladle preheat bucket capacity exceeded")
            diagnostics["alloy_crew_minutes"] += alloy_usage[(scenario_id, index)]
            diagnostics["lab_minutes"] += lab_usage[(scenario_id, index)]

    for scenario_id, scenario in data["scenarios"].items():
        for index, slot in enumerate(data["slots"]):
            demand = oxygen_usage[(scenario_id, index)]
            if scenario_id == "OXYGEN_TIGHT":
                supply = float(slot["oxygen_supply_tonnes_OXYGEN_TIGHT"])
            else:
                supply = float(slot["oxygen_supply_tonnes"])
            shortage = max(0.0, demand - supply)
            vent = max(0.0, supply - demand - 18.0)
            scenario_scores[scenario_id] += shortage * float(data["config"]["oxygen_shortage_penalty_per_tonne"])
            scenario_scores[scenario_id] += vent * float(data["config"]["oxygen_vent_penalty_per_tonne"])
            scenario_scores[scenario_id] += energy_usage[(scenario_id, index)] * float(slot["electricity_price_per_mwh"]) * float(data["config"]["electricity_cost_scale"])
            diagnostics["oxygen_shortage_tonnes"] += shortage
            diagnostics["oxygen_vent_tonnes"] += vent

    total = 0.0
    for scenario_id, scenario in data["scenarios"].items():
        weighted = scenario_scores[scenario_id] * float(scenario["weight"]) * float(data["config"]["scenario_risk_weight_scale"])
        total += weighted
        diagnostics[f"scenario_score_{scenario_id}"] = scenario_scores[scenario_id]

    return {
        "feasible": len(errors) == 0,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": total,
        "score": total,
        "total_cost": total,
        "diagnostics": dict(sorted(diagnostics.items())),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    data = load_data(args.env_dir)
    ops, errors = parse_solution(args.solution, data)
    if errors:
        payload = {"feasible": False, "errors": errors[:200], "error_count": len(errors), "objective": None, "score": None}
    else:
        payload = evaluate(ops, data)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "stochastic_surgery_capacity_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def to_int(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def to_float(row: dict[str, str], key: str) -> float:
    return float(row[key])


def flag(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def pipe_set(text: str) -> set[str]:
    return {item.strip() for item in text.split("|") if item.strip()}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    cases = {row["case_id"]: row for row in read_csv(data_dir / "surgery_cases.csv")}
    blocks = {row["block_id"]: row for row in read_csv(data_dir / "or_blocks.csv")}
    surgeons = {row["surgeon_id"]: row for row in read_csv(data_dir / "surgeons.csv")}
    equipment_pools = {row["equipment_pool"]: row for row in read_csv(data_dir / "equipment_pools.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    anesthesia_limits = {
        (to_int(row, "day"), row["anesthesia_type"]): to_int(row, "max_cases")
        for row in read_csv(data_dir / "anesthesia_limits.csv")
    }
    recovery_capacity = {
        (to_int(row, "night"), row["ward"]): to_int(row, "capacity")
        for row in read_csv(data_dir / "recovery_capacity.csv")
    }
    icu_capacity = {
        to_int(row, "night"): to_int(row, "capacity")
        for row in read_csv(data_dir / "icu_capacity.csv")
    }
    pacu_capacity = read_csv(data_dir / "pacu_capacity.csv")
    return {
        "config": config,
        "cases": cases,
        "blocks": blocks,
        "surgeons": surgeons,
        "equipment_pools": equipment_pools,
        "scenarios": scenarios,
        "anesthesia_limits": anesthesia_limits,
        "recovery_capacity": recovery_capacity,
        "icu_capacity": icu_capacity,
        "pacu_capacity": pacu_capacity,
    }


def block_eligible(case: dict[str, str], block: dict[str, str]) -> tuple[bool, str]:
    if case["specialty"] not in pipe_set(block["allowed_specialties"]):
        return False, f"specialty {case['specialty']} is not accepted by block {block['block_id']}"
    if to_int(block, "day") < to_int(case, "ready_day"):
        return False, f"block day {block['day']} is before ready_day {case['ready_day']}"
    if flag(case, "pediatric") and not flag(block, "pediatric_capable"):
        return False, "pediatric case needs a pediatric-capable block"
    if flag(case, "needs_cardiac_monitoring") and not flag(block, "cardiac_capable"):
        return False, "cardiac-monitoring case needs a cardiac-capable block"
    if flag(case, "icu_need") and not flag(block, "icu_direct"):
        return False, "ICU-direct case needs an ICU-direct block"
    return True, ""


def parse_solution(solution_path: Path) -> tuple[dict[str, str | None], dict[str, int], dict[str, int], list[str]]:
    required = ["row_type", "case_id", "block_id", "sequence", "start_minute", "decision"]
    decisions: dict[str, str | None] = {}
    sequences: dict[str, int] = {}
    starts: dict[str, int] = {}
    errors: list[str] = []
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return decisions, sequences, starts, [f"Solution columns must be exactly {required}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in required):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            case_id = (row.get("case_id") or "").strip()
            block_id = (row.get("block_id") or "").strip()
            sequence_text = (row.get("sequence") or "").strip()
            start_text = (row.get("start_minute") or "").strip()
            decision = (row.get("decision") or "").strip().lower()
            if row_type != "case":
                errors.append(f"Line {line_no}: row_type must be case")
            if not case_id:
                errors.append(f"Line {line_no}: case_id is required")
                continue
            if case_id in decisions:
                errors.append(f"Line {line_no}: duplicate row for case {case_id}")
                continue
            if decision == "schedule":
                if not block_id:
                    errors.append(f"Line {line_no}: scheduled case {case_id} needs block_id")
                    continue
                try:
                    sequence = int(float(sequence_text))
                except Exception:
                    errors.append(f"Line {line_no}: scheduled case {case_id} needs an integer sequence")
                    continue
                try:
                    start_minute = int(float(start_text))
                except Exception:
                    errors.append(f"Line {line_no}: scheduled case {case_id} needs an integer start_minute")
                    continue
                if sequence <= 0:
                    errors.append(f"Line {line_no}: sequence must be positive for case {case_id}")
                if start_minute < 0:
                    errors.append(f"Line {line_no}: start_minute must be nonnegative for case {case_id}")
                decisions[case_id] = block_id
                sequences[case_id] = sequence
                starts[case_id] = start_minute
            elif decision == "defer":
                if block_id or sequence_text or start_text:
                    errors.append(f"Line {line_no}: deferred case {case_id} must leave block_id, sequence, and start_minute blank")
                decisions[case_id] = None
            else:
                errors.append(f"Line {line_no}: decision must be schedule or defer")
    return decisions, sequences, starts, errors


def case_duration(case: dict[str, str], scenario: dict[str, str]) -> float:
    factor = to_float(scenario, f"{case['anesthesia_type']}_factor")
    extra = to_float(scenario, "high_acuity_extra_min") if flag(case, "high_acuity") else 0.0
    return to_float(case, "expected_duration_min") * factor + extra


def emergency_minutes_for(block: dict[str, str], scenario: dict[str, str]) -> float:
    if to_int(scenario, "emergency_day") == to_int(block, "day") and scenario["emergency_room"] == block["room"]:
        return to_float(scenario, "emergency_minutes")
    return 0.0


def emergency_pacu_interval(block: dict[str, str], scenario: dict[str, str]) -> tuple[int, float, float] | None:
    if to_int(scenario, "emergency_day") != to_int(block, "day") or scenario["emergency_room"] != block["room"]:
        return None
    if to_float(scenario, "emergency_minutes") <= EPS or to_float(scenario, "emergency_pacu_minutes") <= EPS:
        return None
    finish = to_float(scenario, "emergency_start_minute") + to_float(scenario, "emergency_minutes")
    return to_int(block, "day"), finish, finish + to_float(scenario, "emergency_pacu_minutes")


def intervals_overlap(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return min(left[1], right[1]) > max(left[0], right[0]) + EPS


def cvar_tail(costs: list[tuple[float, float]], alpha: float) -> float:
    tail_mass = max(1.0 - alpha, EPS)
    ordered = sorted(costs, key=lambda item: item[0])
    cumulative = 0.0
    tail_total = 0.0
    remaining = tail_mass
    for cost, probability in ordered:
        next_cumulative = cumulative + probability
        if next_cumulative > alpha + EPS:
            mass = min(probability, next_cumulative - alpha, remaining)
            tail_total += mass * cost
            remaining -= mass
            if remaining <= EPS:
                break
        cumulative = next_cumulative
    return tail_total / tail_mass


def build_timeline(
    block_id: str,
    case_ids: list[str],
    data: dict[str, Any],
    starts: dict[str, int],
    sequences: dict[str, int],
    scenario: dict[str, str],
) -> tuple[float, list[tuple[str, float, float]]]:
    config = data["config"]
    cases = data["cases"]
    ordered = sorted(case_ids, key=lambda case_id: (sequences[case_id], starts[case_id], case_id))
    current_end = 0.0
    timeline: list[tuple[str, float, float]] = []
    for index, case_id in enumerate(ordered):
        planned_start = float(starts[case_id])
        if index == 0:
            actual_start = max(planned_start, float(config["first_case_setup_minutes"]))
        else:
            actual_start = max(planned_start, current_end + float(config["turnover_minutes"]))
        finish = actual_start + case_duration(cases[case_id], scenario)
        timeline.append((case_id, actual_start, finish))
        current_end = finish
    return current_end, timeline


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    cases = data["cases"]
    blocks = data["blocks"]
    surgeons = data["surgeons"]
    equipment_pools = data["equipment_pools"]
    decisions, sequences, starts, errors = parse_solution(solution_path)

    unknown_cases = sorted(set(decisions) - set(cases))
    missing_cases = sorted(set(cases) - set(decisions))
    for case_id in unknown_cases:
        errors.append(f"Unknown case_id {case_id}")
    for case_id in missing_cases:
        errors.append(f"Missing row for case {case_id}")

    by_block: dict[str, list[str]] = defaultdict(list)
    for case_id, block_id in decisions.items():
        if case_id not in cases or block_id is None:
            continue
        if block_id not in blocks:
            errors.append(f"Case {case_id} is assigned to unknown block {block_id}")
            continue
        ok, reason = block_eligible(cases[case_id], blocks[block_id])
        if not ok:
            errors.append(f"Case {case_id} cannot use block {block_id}: {reason}")
        by_block[block_id].append(case_id)

    for block_id, case_ids in by_block.items():
        block = blocks[block_id]
        seq_values = [sequences[case_id] for case_id in case_ids if case_id in sequences]
        if len(seq_values) != len(set(seq_values)):
            errors.append(f"Block {block_id} has duplicate sequence values")
        if len(case_ids) > to_int(block, "max_cases"):
            errors.append(f"Block {block_id} exceeds max_cases {block['max_cases']}")
        high_count = sum(flag(cases[case_id], "high_acuity") for case_id in case_ids)
        if high_count > to_int(block, "max_high_acuity"):
            errors.append(f"Block {block_id} exceeds max_high_acuity {block['max_high_acuity']}")
        infection_cases = [case_id for case_id in case_ids if flag(cases[case_id], "infection_flag")]
        if len(infection_cases) > 1:
            errors.append(f"Block {block_id} has more than one infection-control case")
        if infection_cases:
            max_sequence = max(seq_values)
            inf_case = infection_cases[0]
            if sequences.get(inf_case) != max_sequence:
                errors.append(f"Infection-control case {inf_case} must be last in block {block_id}")

        ordered = sorted(case_ids, key=lambda case_id: (sequences[case_id], starts[case_id], case_id))
        previous_case = None
        previous_finish = None
        for case_id in ordered:
            start = starts[case_id]
            duration = to_float(cases[case_id], "expected_duration_min")
            if previous_case is None:
                if start + EPS < float(config["first_case_setup_minutes"]):
                    errors.append(f"Case {case_id} in block {block_id} starts before first-case setup time")
            else:
                required_start = previous_finish + float(config["turnover_minutes"])
                if start + EPS < required_start:
                    errors.append(f"Case {case_id} in block {block_id} starts before turnover after {previous_case}")
            if start + duration > to_float(block, "regular_minutes") + float(config["max_planned_overtime_minutes"]) + EPS:
                errors.append(f"Case {case_id} planned expected finish exceeds block {block_id} planned overtime buffer")
            previous_case = case_id
            previous_finish = start + duration

    anesthesia_counts: dict[tuple[int, str], int] = defaultdict(int)
    for case_id, block_id in decisions.items():
        if case_id in cases and block_id in blocks:
            key = (to_int(blocks[block_id], "day"), cases[case_id]["anesthesia_type"])
            anesthesia_counts[key] += 1
    for key, count in anesthesia_counts.items():
        limit = data["anesthesia_limits"].get(key)
        if limit is None:
            errors.append(f"No anesthesia limit row for day {key[0]} type {key[1]}")
        elif count > limit:
            errors.append(f"Day {key[0]} anesthesia type {key[1]} has {count} cases, above limit {limit}")

    surgeon_day_cases: dict[tuple[str, int], list[str]] = defaultdict(list)
    for case_id, block_id in decisions.items():
        if case_id not in cases or block_id not in blocks:
            continue
        case = cases[case_id]
        surgeon_id = case["primary_surgeon"]
        surgeon = surgeons.get(surgeon_id)
        day = to_int(blocks[block_id], "day")
        if surgeon is None:
            errors.append(f"Case {case_id} references unknown surgeon {surgeon_id}")
            continue
        if case["specialty"] not in pipe_set(surgeon["specialties"]):
            errors.append(f"Surgeon {surgeon_id} is not credentialed for case {case_id} specialty {case['specialty']}")
        if str(day) not in pipe_set(surgeon["available_days"]):
            errors.append(f"Surgeon {surgeon_id} is unavailable on day {day} for case {case_id}")
        surgeon_day_cases[(surgeon_id, day)].append(case_id)

    for (surgeon_id, day), case_ids in surgeon_day_cases.items():
        surgeon = surgeons[surgeon_id]
        if len(case_ids) > to_int(surgeon, "max_cases_per_day"):
            errors.append(f"Surgeon {surgeon_id} has {len(case_ids)} cases on day {day}, above max_cases_per_day")
        total_minutes = sum(to_float(cases[case_id], "expected_duration_min") for case_id in case_ids)
        if total_minutes > to_float(surgeon, "max_minutes_per_day") + EPS:
            errors.append(f"Surgeon {surgeon_id} has {total_minutes:.1f} expected minutes on day {day}, above max_minutes_per_day")
        intervals = sorted(
            (starts[case_id], starts[case_id] + to_float(cases[case_id], "expected_duration_min"), case_id)
            for case_id in case_ids
        )
        for left, right in zip(intervals, intervals[1:]):
            if intervals_overlap((left[0], left[1]), (right[0], right[1])):
                errors.append(f"Surgeon {surgeon_id} has overlapping planned cases {left[2]} and {right[2]} on day {day}")

    equipment_day_cases: dict[tuple[str, int], list[str]] = defaultdict(list)
    for case_id, block_id in decisions.items():
        if case_id not in cases or block_id not in blocks:
            continue
        case = cases[case_id]
        pool_id = case.get("equipment_pool", "").strip()
        day = to_int(blocks[block_id], "day")
        pool = equipment_pools.get(pool_id)
        if pool is None:
            errors.append(f"Case {case_id} references unknown equipment_pool {pool_id}")
            continue
        if case["specialty"] not in pipe_set(pool["allowed_specialties"]):
            errors.append(f"Case {case_id} specialty {case['specialty']} is not eligible for equipment pool {pool_id}")
        equipment_day_cases[(pool_id, day)].append(case_id)

    for (pool_id, day), case_ids in equipment_day_cases.items():
        pool = equipment_pools[pool_id]
        if len(case_ids) > to_int(pool, "max_uses_per_day"):
            errors.append(
                f"Equipment pool {pool_id} has {len(case_ids)} uses on day {day}, "
                f"above max_uses_per_day {pool['max_uses_per_day']}"
            )
        events: list[tuple[float, int, str]] = []
        for case_id in case_ids:
            start = float(starts[case_id])
            end = start + to_float(cases[case_id], "expected_duration_min") + to_float(pool, "turnaround_minutes")
            events.append((start, 1, case_id))
            events.append((end, -1, case_id))
        occupancy = 0
        peak = 0
        for _, delta, _ in sorted(events, key=lambda item: (item[0], item[1])):
            occupancy += delta
            peak = max(peak, occupancy)
        if peak > to_int(pool, "units"):
            errors.append(
                f"Equipment pool {pool_id} reaches occupancy {peak} on day {day}, "
                f"above available units {pool['units']}"
            )

    if errors:
        return {
            "feasible": False,
            "errors": errors,
            "error_count": len(errors),
        }

    first_stage = 0.0
    for case_id, block_id in decisions.items():
        case = cases[case_id]
        if block_id is None:
            first_stage += to_float(case, "defer_penalty")
        else:
            tardy_days = max(0, to_int(blocks[block_id], "day") - to_int(case, "due_day"))
            first_stage += tardy_days * to_float(case, "priority_weight") * float(config["tardiness_cost_per_priority_day"])
    for block_id, case_ids in by_block.items():
        if case_ids:
            first_stage += to_float(blocks[block_id], "open_cost")

    scenario_costs: dict[str, float] = {}
    weighted_expected = 0.0
    for scenario_id, scenario in data["scenarios"].items():
        scenario_cost = 0.0
        pacu_intervals: list[tuple[int, float, float]] = []
        for block_id, case_ids in by_block.items():
            if not case_ids:
                continue
            block = blocks[block_id]
            block_finish, timeline = build_timeline(block_id, case_ids, data, starts, sequences, scenario)
            effective_finish = block_finish + emergency_minutes_for(block, scenario)
            overtime = max(0.0, effective_finish - to_float(block, "regular_minutes"))
            idle = max(0.0, to_float(block, "regular_minutes") - effective_finish)
            scenario_cost += overtime * float(config["overtime_cost_per_minute"])
            scenario_cost += idle * float(config["idle_cost_per_minute"])
            day = to_int(block, "day")
            for case_id, _, finish in timeline:
                pacu_intervals.append((day, finish, finish + to_float(cases[case_id], "pacu_minutes")))
            emergency_interval = emergency_pacu_interval(block, scenario)
            if emergency_interval is not None:
                pacu_intervals.append(emergency_interval)

        for bucket in data["pacu_capacity"]:
            day = to_int(bucket, "day")
            interval = (to_float(bucket, "bucket_start_minute"), to_float(bucket, "bucket_end_minute"))
            occupancy = sum(
                1
                for case_day, start, end in pacu_intervals
                if case_day == day and intervals_overlap((start, end), interval)
            )
            overflow = max(0, occupancy - to_int(bucket, "capacity"))
            if overflow:
                hours = (interval[1] - interval[0]) / 60.0
                scenario_cost += overflow * hours * float(config["pacu_overflow_cost_per_bed_hour"])

        ward_occ: dict[tuple[int, str], float] = defaultdict(float)
        icu_occ: dict[int, float] = defaultdict(float)
        for case_id, block_id in decisions.items():
            if block_id is None:
                continue
            case = cases[case_id]
            day = to_int(blocks[block_id], "day")
            for night in range(day, day + to_int(case, "los_nights")):
                ward_occ[(night, case["ward"])] += 1.0
            if flag(case, "icu_need"):
                icu_occ[day] += 1.0
        emergency_ward_night = to_int(scenario, "emergency_ward_night")
        if emergency_ward_night > 0 and to_float(scenario, "emergency_ward_beds") > EPS:
            ward_occ[(emergency_ward_night, scenario["emergency_ward"])] += to_float(scenario, "emergency_ward_beds")
        emergency_icu_night = to_int(scenario, "emergency_icu_night")
        if emergency_icu_night > 0:
            icu_occ[emergency_icu_night] += to_float(scenario, "emergency_icu_beds")

        for key, occ in ward_occ.items():
            cap = data["recovery_capacity"].get(key, 0)
            overflow = max(0.0, occ - cap)
            scenario_cost += overflow * float(config["ward_overflow_cost_per_bed_night"])
        for night, occ in icu_occ.items():
            cap = data["icu_capacity"].get(night, 0)
            overflow = max(0.0, occ - cap)
            scenario_cost += overflow * float(config["icu_overflow_cost_per_bed_night"])

        scenario_costs[scenario_id] = scenario_cost
        weighted_expected += to_float(scenario, "probability") * scenario_cost

    tail = cvar_tail(
        [(cost, to_float(data["scenarios"][scenario_id], "probability")) for scenario_id, cost in scenario_costs.items()],
        float(config["tail_risk_alpha"]),
    )
    total = first_stage + weighted_expected + float(config["tail_risk_weight"]) * tail
    return {
        "feasible": True,
        "errors": [],
        "error_count": 0,
        "objective": total,
        "total_cost": total,
        "first_stage_cost": first_stage,
        "expected_scenario_cost": weighted_expected,
        "tail_risk_cost": float(config["tail_risk_weight"]) * tail,
        "scenario_costs": scenario_costs,
        "scheduled_cases": sum(block_id is not None for block_id in decisions.values()),
        "deferred_cases": sum(block_id is None for block_id in decisions.values()),
        "opened_blocks": sum(bool(case_ids) for case_ids in by_block.values()),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    result = validate_and_score(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

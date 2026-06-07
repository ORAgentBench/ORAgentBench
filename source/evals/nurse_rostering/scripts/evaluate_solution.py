#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "nurse_rostering"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-8


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def to_bool(value: str) -> bool:
    return str(value).strip() in {"1", "true", "True", "yes", "Y"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)

    days_rows = sorted(read_csv(data_dir / "days.csv"), key=lambda r: int(r["day_index"]))
    days = {row["day"]: row for row in days_rows}
    day_order = [row["day"] for row in days_rows]
    day_index = {day: i for i, day in enumerate(day_order)}
    skills = {row["skill_id"]: row for row in read_csv(data_dir / "skills.csv")}
    shifts = {row["shift_id"]: row for row in read_csv(data_dir / "shifts.csv")}
    contracts = {row["contract_id"]: row for row in read_csv(data_dir / "contracts.csv")}
    nurses = {row["nurse_id"]: row for row in read_csv(data_dir / "nurses.csv")}
    abilities = {
        (row["nurse_id"], row["shift_id"], row["skill_id"]): row
        for row in read_csv(data_dir / "nurse_skills.csv")
    }
    coverage_rows = read_csv(data_dir / "coverage_requirements.csv")
    coverage = {
        (row["day"], row.get("period") or shifts[row["shift_id"]]["period"], row["skill_id"]): row
        for row in coverage_rows
    }
    forbidden_successions = {
        (row["previous_shift_id"], row["next_shift_id"])
        for row in read_csv(data_dir / "shift_forbidden_successions.csv")
    }
    contract_rest_rules = read_csv(data_dir / "contract_rest_rules.csv")
    contract_dayoff_rules = read_csv(data_dir / "contract_dayoff_rules.csv")
    period_consecutiveness_rules = read_csv(data_dir / "period_consecutiveness_rules.csv")
    preassignments = read_csv(data_dir / "preassignments.csv")
    preferences = read_csv(data_dir / "preferences.csv")
    incompatibilities = read_csv(data_dir / "incompatibilities.csv")
    workteam_rules = read_csv(data_dir / "workteam_rules.csv")
    charge_coverage_rules = read_csv(data_dir / "charge_coverage_rules.csv")
    fairness_rules = read_csv(data_dir / "fairness_rules.csv")

    weekend_days: dict[str, list[str]] = defaultdict(list)
    for day, row in days.items():
        weekend_id = row["weekend_id"].strip()
        if weekend_id:
            weekend_days[weekend_id].append(day)
    for weekend_id in weekend_days:
        weekend_days[weekend_id].sort(key=lambda d: day_index[d])

    return {
        "config": config,
        "days": days,
        "day_order": day_order,
        "day_index": day_index,
        "skills": skills,
        "shifts": shifts,
        "contracts": contracts,
        "nurses": nurses,
        "abilities": abilities,
        "coverage": coverage,
        "forbidden_successions": forbidden_successions,
        "contract_rest_rules": contract_rest_rules,
        "contract_dayoff_rules": contract_dayoff_rules,
        "period_consecutiveness_rules": period_consecutiveness_rules,
        "preassignments": preassignments,
        "preferences": preferences,
        "incompatibilities": incompatibilities,
        "workteam_rules": workteam_rules,
        "charge_coverage_rules": charge_coverage_rules,
        "fairness_rules": fairness_rules,
        "weekend_days": dict(weekend_days),
    }


def parse_solution(solution_path: Path) -> tuple[set[tuple[str, str, str, str]], list[str]]:
    required = ["nurse_id", "day", "shift_id", "skill_id"]
    assignments: set[tuple[str, str, str, str]] = set()
    errors: list[str] = []

    with solution_path.open(newline="") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != required:
            errors.append(f"Solution columns must be exactly {required}")
            return assignments, errors

        for line_no, row in enumerate(reader, start=2):
            nurse = row["nurse_id"].strip()
            day = row["day"].strip()
            shift = row["shift_id"].strip()
            skill = row["skill_id"].strip()
            if not any((nurse, day, shift, skill)):
                continue
            key = (nurse, day, shift, skill)
            if key in assignments:
                errors.append(f"Line {line_no}: duplicate assignment {key}")
            assignments.add(key)

    return assignments, errors


def shift_start(day_pos: int, shift: dict[str, str]) -> int:
    return day_pos * 1440 + int(shift["start_minute"])


def shift_end(day_pos: int, shift: dict[str, str]) -> int:
    return shift_start(day_pos, shift) + int(shift["duration_minutes"])


def matches_preference(
    assignment: tuple[str, str, str, str],
    nurse: str,
    day: str,
    shift: str,
    skill: str,
) -> bool:
    a_nurse, a_day, a_shift, a_skill = assignment
    if a_nurse != nurse or a_day != day:
        return False
    if shift and a_shift != shift:
        return False
    if skill and a_skill != skill:
        return False
    return True


def day_matches_scope(day_row: dict[str, str], scope: str) -> bool:
    if scope == "all":
        return True
    if scope == "weekday":
        return not to_bool(day_row["is_weekend"])
    if scope == "weekend":
        return to_bool(day_row["is_weekend"])
    if scope == "holiday":
        return to_bool(day_row["is_holiday"])
    raise ValueError(f"Unknown workteam day_scope: {scope}")


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    assignments, errors = parse_solution(solution_path)

    config = data["config"]
    weights = config["objective_weights"]
    days = data["days"]
    day_order = data["day_order"]
    day_index = data["day_index"]
    shifts = data["shifts"]
    contracts = data["contracts"]
    nurses = data["nurses"]
    abilities = data["abilities"]
    coverage = data["coverage"]
    forbidden_successions = data["forbidden_successions"]
    weekend_days = data["weekend_days"]
    special_status_codes = set(config.get("special_status_codes", {"A": "", "S": "", "R": ""}))
    counted_status_codes = special_status_codes - {"R"}

    cost_breakdown: dict[str, float] = defaultdict(float)
    nurse_day: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    nurse_day_shift: dict[tuple[str, str, str], list[str]] = defaultdict(list)
    nurse_day_period: dict[tuple[str, str, str], list[tuple[str, str]]] = defaultdict(list)
    nurse_day_period_skill: dict[tuple[str, str, str, str], list[str]] = defaultdict(list)
    detailed_work: set[tuple[str, str]] = set()
    counted_status: dict[tuple[str, str], str] = {}
    status_assignment: set[tuple[str, str, str]] = set()
    coverage_count: dict[tuple[str, str, str], int] = defaultdict(int)

    for nurse, day, shift, skill in assignments:
        if nurse not in nurses:
            errors.append(f"Unknown nurse_id: {nurse}")
        if day not in days:
            errors.append(f"Unknown day: {day}")
        if shift in special_status_codes:
            if skill:
                errors.append(f"Special status {shift} for {nurse} on {day} must have blank skill_id")
            nurse_day[(nurse, day)].append((shift, ""))
            if shift in counted_status_codes:
                counted_status[(nurse, day)] = shift
            status_assignment.add((nurse, day, shift))
            continue
        if shift not in shifts:
            errors.append(f"Unknown shift_id: {shift}")
            continue
        period = shifts[shift]["period"]
        if (day, period, skill) not in coverage:
            errors.append(f"Assignment has no coverage requirement: {(day, period, skill)}")
        if (nurse, shift, skill) not in abilities:
            errors.append(f"Nurse {nurse} is not eligible for {shift}/{skill}")
        else:
            if not to_bool(abilities[(nurse, shift, skill)]["standard"]):
                cost_breakdown["standard_shift"] += float(weights["standard_shift"])

        nurse_day[(nurse, day)].append((shift, skill))
        nurse_day_shift[(nurse, day, shift)].append(skill)
        nurse_day_period[(nurse, day, period)].append((shift, skill))
        nurse_day_period_skill[(nurse, day, period, skill)].append(shift)
        detailed_work.add((nurse, day))
        coverage_count[(day, period, skill)] += 1

    for (nurse, day), items in nurse_day.items():
        if len(items) > 1:
            errors.append(f"Nurse {nurse} has more than one assignment on {day}: {items}")

    for key, row in coverage.items():
        assigned = coverage_count.get(key, 0)
        min_required = int(row["min_required"])
        optimal = int(row["optimal_required"])
        max_allowed = int(row["max_allowed"])
        insufficient = max(0, min_required - assigned)
        understaffing = max(0, optimal - assigned)
        exceeding = max(0, assigned - optimal)
        if assigned > max_allowed:
            errors.append(f"Coverage maximum exceeded for {key}: {assigned} > {max_allowed}")
        cost_breakdown["insufficient_staffing"] += insufficient * float(weights["insufficient_staffing"])
        cost_breakdown["understaffing"] += understaffing * float(weights["understaffing"])
        cost_breakdown["exceeding_staffing"] += exceeding * float(weights["exceeding_staffing"])

    assignment_set = set(assignments)
    for row in data["preassignments"]:
        nurse = row["nurse_id"]
        day = row["day"]
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        assignment_type = row["assignment_type"]
        has_any = bool(nurse_day.get((nurse, day)))
        works = (nurse, day) in detailed_work

        if assignment_type == "fixed_off":
            if hard and has_any:
                errors.append(f"Hard fixed-off violated: {nurse} on {day}")
            elif not hard and has_any:
                cost_breakdown["preassignment"] += penalty
        elif assignment_type == "fixed_rest":
            non_rest = [item for item in nurse_day.get((nurse, day), []) if item[0] != "R"]
            if hard and non_rest:
                errors.append(f"Hard fixed-rest violated: {nurse} on {day}")
            elif not hard and non_rest:
                cost_breakdown["preassignment"] += penalty
        elif assignment_type == "fixed_status":
            required = (nurse, day, row["shift_id"], "")
            if hard and required not in assignment_set:
                errors.append(f"Hard fixed-status violated: {required}")
            elif not hard and required not in assignment_set:
                cost_breakdown["preassignment"] += penalty
        elif assignment_type == "fixed_shift":
            required = (nurse, day, row["shift_id"], row["skill_id"])
            if hard and required not in assignment_set:
                errors.append(f"Hard fixed-shift violated: {required}")
            elif not hard and required not in assignment_set:
                cost_breakdown["preassignment"] += penalty

    for row in data["preferences"]:
        nurse = row["nurse_id"]
        day = row["day"]
        shift = row["shift_id"].strip()
        skill = row["skill_id"].strip()
        penalty = float(row["penalty"])
        pref_type = row["preference_type"]
        matched = any(matches_preference(a, nurse, day, shift, skill) for a in assignments)
        works = bool(nurse_day.get((nurse, day)))
        if pref_type == "prefer_off" and works:
            cost_breakdown["preferences"] += penalty
        elif pref_type == "avoid_assignment" and matched:
            cost_breakdown["preferences"] += penalty
        elif pref_type == "prefer_assignment" and not matched:
            cost_breakdown["preferences"] += penalty

    rest_rules_by_contract: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in data["contract_rest_rules"]:
        rest_rules_by_contract[row["contract_id"]].append(
            (int(row["number_of_consecutive_assignments"]), int(row["min_rest_minutes"]))
        )

    dayoff_rules_by_contract: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in data["contract_dayoff_rules"]:
        dayoff_rules_by_contract[row["contract_id"]].append(
            (int(row["number_of_preceding_working_days"]), int(row["min_days_off"]))
        )

    counted_assignment_values: dict[tuple[str, str], int] = {}

    for nurse, nrow in nurses.items():
        contract = contracts[nrow["contract_id"]]
        working_weekdays = {
            item.strip()
            for item in contract.get("working_weekdays", "").split(";")
            if item.strip()
        }
        average_minutes = int(float(contract.get("average_work_minutes", 0) or 0))

        def contract_assignment(day: str) -> int:
            if (nurse, day) in detailed_work:
                return 1
            if (nurse, day) in counted_status and days[day]["weekday"] in working_weekdays:
                return 1
            return 0

        y = {day: contract_assignment(day) for day in day_order}
        for day, value in y.items():
            counted_assignment_values[(nurse, day)] = value
        total_assignments = sum(y.values())
        total_minutes = total_assignments * average_minutes

        if total_assignments < int(contract["min_assignments"]):
            errors.append(
                f"{nurse} has too few assignments: {total_assignments} < {contract['min_assignments']}"
            )
        if total_assignments > int(contract["max_assignments"]):
            errors.append(
                f"{nurse} has too many assignments: {total_assignments} > {contract['max_assignments']}"
            )
        if total_minutes < int(contract["min_work_minutes"]):
            errors.append(
                f"{nurse} has too few work minutes: {total_minutes} < {contract['min_work_minutes']}"
            )
        if total_minutes > int(contract["max_work_minutes"]):
            errors.append(
                f"{nurse} has too many work minutes: {total_minutes} > {contract['max_work_minutes']}"
            )

        max_work = int(contract["max_consecutive_working_days"])
        for start in range(0, len(day_order) - max_work):
            window = day_order[start : start + max_work + 1]
            if sum(y[d] for d in window) > max_work:
                errors.append(f"{nurse} exceeds max consecutive working days in {window}")

        max_off = int(contract["max_consecutive_days_off"])
        for start in range(0, len(day_order) - max_off):
            window = day_order[start : start + max_off + 1]
            if sum(y[d] for d in window) == 0:
                errors.append(f"{nurse} exceeds max consecutive days off in {window}")

        for required_work, required_off in dayoff_rules_by_contract.get(nrow["contract_id"], []):
            for start in range(0, len(day_order) - required_work - required_off + 1):
                preceding = day_order[start : start + required_work]
                following = day_order[start + required_work : start + required_work + required_off]
                if sum(y[d] for d in preceding) == required_work and sum(1 - y[d] for d in following) < required_off:
                    errors.append(
                        f"{nurse} violates recovery-day rule after {required_work} counted assignments: "
                        f"{preceding} must be followed by at least {required_off} off day(s) in {following}"
                    )

        rest_rules = rest_rules_by_contract.get(
            nrow["contract_id"], [(1, int(contract["min_rest_minutes"]))]
        )
        for pos, day in enumerate(day_order[:-1]):
            next_day = day_order[pos + 1]
            streak = 0
            for back in range(pos, -1, -1):
                if y[day_order[back]]:
                    streak += 1
                else:
                    break
            for prev_shift, _prev_skill in nurse_day.get((nurse, day), []):
                if prev_shift not in shifts:
                    continue
                for next_shift, _next_skill in nurse_day.get((nurse, next_day), []):
                    if next_shift not in shifts:
                        continue
                    if (prev_shift, next_shift) in forbidden_successions:
                        errors.append(
                            f"Forbidden succession for {nurse}: {day} {prev_shift} -> {next_day} {next_shift}"
                        )
                    rest = shift_start(pos + 1, shifts[next_shift]) - shift_end(pos, shifts[prev_shift])
                    for required_streak, min_rest in rest_rules:
                        if streak >= required_streak and rest < min_rest:
                            errors.append(
                                f"Minimum rest after {required_streak} consecutive assignment(s) violated "
                                f"for {nurse}: {day} {prev_shift} -> {next_day} {next_shift} "
                                f"gives {rest} < {min_rest} minutes"
                            )

        for row in data["period_consecutiveness_rules"]:
            period = row["period"]
            skill = row["skill_id"].strip()
            min_run = int(row["min_consecutive_assignments"])
            max_run = int(row["max_consecutive_assignments"])
            period_work = [
                1
                if (
                    (skill and nurse_day_period_skill.get((nurse, day, period, skill)))
                    or (not skill and nurse_day_period.get((nurse, day, period)))
                )
                else 0
                for day in day_order
            ]
            for start in range(0, len(day_order) - max_run):
                if sum(period_work[start : start + max_run + 1]) > max_run:
                    window = day_order[start : start + max_run + 1]
                    errors.append(
                        f"{nurse} exceeds max consecutive {period} assignments in {window}"
                    )
            if min_run > 1:
                run_start = None
                for pos, value in enumerate(period_work + [0]):
                    if value and run_start is None:
                        run_start = pos
                    elif not value and run_start is not None:
                        run_len = pos - run_start
                        if run_len < min_run:
                            window = day_order[run_start:pos]
                            errors.append(
                                f"{nurse} has too short a {period} assignment run {window}: "
                                f"{run_len} < {min_run}"
                            )
                        run_start = None

        night_days = [
            day_index[day]
            for day in day_order
            for shift, _skill in nurse_day.get((nurse, day), [])
            if shift in shifts and to_bool(shifts[shift]["is_night"])
        ]
        min_night_gap = int(contract["minimum_night_gap_days"])
        for i, left in enumerate(night_days):
            for right in night_days[i + 1 :]:
                if right - left <= min_night_gap:
                    errors.append(
                        f"Night gap violated for {nurse}: {day_order[left]} and {day_order[right]}"
                    )

        sundays = sum(y[day] for day in day_order if to_bool(days[day]["is_sunday"]))
        holidays = sum(
            1
            for day in day_order
            if to_bool(days[day]["is_holiday"]) and (nurse, day) in detailed_work
        )
        if sundays > int(contract["max_sundays"]):
            errors.append(f"{nurse} exceeds max Sundays: {sundays} > {contract['max_sundays']}")
        if holidays > int(contract["max_holidays"]):
            errors.append(f"{nurse} exceeds max holidays: {holidays} > {contract['max_holidays']}")

        worked_weekends = 0
        for weekend_id, wdays in weekend_days.items():
            worked = [y[d] for d in wdays]
            if any(worked):
                worked_weekends += 1
            if to_bool(contract["complete_weekend"]) and len(wdays) == 2 and worked[0] != worked[1]:
                errors.append(f"{nurse} violates complete-weekend rule for {weekend_id}")
        if worked_weekends > int(contract["max_weekends"]):
            errors.append(
                f"{nurse} exceeds max working weekends: {worked_weekends} > {contract['max_weekends']}"
            )

    for row in data["incompatibilities"]:
        nurse_a = row["nurse_id_a"]
        nurse_b = row["nurse_id_b"]
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        scope = row["scope"]
        shift_filter = row["shift_id"].strip()
        for day in day_order:
            if scope == "same_day":
                violation = bool(nurse_day.get((nurse_a, day))) and bool(nurse_day.get((nurse_b, day)))
                label = f"{nurse_a}/{nurse_b} same day {day}"
                if violation and hard:
                    errors.append(f"Hard incompatibility violated: {label}")
                elif violation:
                    cost_breakdown["incompatibility"] += penalty
            elif scope == "same_shift":
                shift_ids = [shift_filter] if shift_filter else list(shifts)
                for shift in shift_ids:
                    violation = bool(nurse_day_shift.get((nurse_a, day, shift))) and bool(
                        nurse_day_shift.get((nurse_b, day, shift))
                    )
                    label = f"{nurse_a}/{nurse_b} same {shift} on {day}"
                    if violation and hard:
                        errors.append(f"Hard incompatibility violated: {label}")
                    elif violation:
                        cost_breakdown["incompatibility"] += penalty

    for row in data["workteam_rules"]:
        shift = row["shift_id"]
        team = {item for item in row["nurse_ids"].split(";") if item}
        min_members = int(row["min_members"])
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        for day in day_order:
            if not day_matches_scope(days[day], row["day_scope"]):
                continue
            assigned_team = sum(
                1
                for nurse in team
                if nurse_day_shift.get((nurse, day, shift))
            )
            violation = max(0, min_members - assigned_team)
            if violation and hard:
                errors.append(f"Hard workteam rule {row['rule_id']} violated on {day}")
            elif violation:
                cost_breakdown["workteam"] += penalty * violation

    for row in data["charge_coverage_rules"]:
        period = row["period"]
        required_skill = row["skill_id"].strip()
        team = {item for item in row["nurse_ids"].split(";") if item}
        min_members = int(row["min_members"])
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        for day in day_order:
            if not day_matches_scope(days[day], row["day_scope"]):
                continue
            period_staff = sum(
                1
                for nurse in nurses
                if nurse_day_period.get((nurse, day, period))
            )
            if period_staff == 0:
                continue
            charge_staff = sum(
                1
                for nurse in team
                if (
                    (required_skill and nurse_day_period_skill.get((nurse, day, period, required_skill)))
                    or (not required_skill and nurse_day_period.get((nurse, day, period)))
                )
            )
            violation = max(0, min_members - charge_staff)
            if violation and hard:
                errors.append(f"Hard charge coverage rule {row['rule_id']} violated on {day}")
            elif violation:
                cost_breakdown["charge_coverage"] += penalty * violation

    def scoped_days(scope: str) -> list[str]:
        return [day for day in day_order if day_matches_scope(days[day], scope)]

    def fairness_metric_value(row: dict[str, str], nurse: str) -> int:
        metric = row["metric"]
        selected_days = scoped_days(row["day_scope"])
        if metric == "counted_assignments":
            return sum(counted_assignment_values.get((nurse, day), 0) for day in selected_days)
        if metric == "period_assignments":
            period = row["period"]
            skill = row["skill_id"].strip()
            return sum(
                1
                for day in selected_days
                if (
                    (skill and nurse_day_period_skill.get((nurse, day, period, skill)))
                    or (not skill and nurse_day_period.get((nurse, day, period)))
                )
            )
        if metric == "status_assignments":
            status_code = row["status_code"].strip()
            return sum(1 for day in selected_days if (nurse, day, status_code) in status_assignment)
        errors.append(f"Unknown fairness metric: {metric}")
        return 0

    for row in data["fairness_rules"]:
        rule_nurses = [item for item in row["nurse_ids"].split(";") if item]
        if not rule_nurses:
            continue
        values = {nurse: fairness_metric_value(row, nurse) for nurse in rule_nurses}
        spread = max(values.values()) - min(values.values())
        allowed = int(row["allowed_difference"])
        excess = max(0, spread - allowed)
        if excess and to_bool(row["hard"]):
            errors.append(
                f"Hard fairness rule {row['rule_id']} violated: spread {spread} > {allowed}"
            )
        elif excess:
            cost_breakdown["fairness"] += float(row["penalty"]) * excess

    total_cost = None if errors else sum(cost_breakdown.values())
    coverage_shortfall = sum(
        max(0, int(row["min_required"]) - coverage_count.get(key, 0))
        for key, row in coverage.items()
    )
    optimal_shortfall = sum(
        max(0, int(row["optimal_required"]) - coverage_count.get(key, 0))
        for key, row in coverage.items()
    )

    return {
        "feasible": not errors,
        "errors": errors,
        "total_cost": None if total_cost is None else round(total_cost, 6),
        "cost_breakdown": {k: round(v, 6) for k, v in sorted(cost_breakdown.items())},
        "assignment_count": len(assignments),
        "minimum_coverage_shortfall": coverage_shortfall,
        "optimal_coverage_shortfall": optimal_shortfall,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a nurse rostering solution.")
    parser.add_argument("--solution", type=Path, required=True, help="Path to solution CSV.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR, help="Public environment directory.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

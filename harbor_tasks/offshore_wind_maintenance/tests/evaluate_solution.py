#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "offshore_wind_maintenance"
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


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def to_bool(value: str) -> bool:
    return value.strip().lower() in {"yes", "true", "1", "y"}


def split_turbines(value: str) -> set[str]:
    return {item.strip() for item in value.split(";") if item.strip()}


def split_values(value: str) -> set[str]:
    return {item.strip() for item in value.split(";") if item.strip()}


def capability_ok(required: str, offered: str) -> bool:
    required = required.strip().lower()
    offered = offered.strip().lower()
    return offered == "cable" or required == offered


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    vessels = {row["vessel_id"]: row for row in read_csv(data_dir / "vessels.csv")}
    turbines = {row["turbine_id"]: row for row in read_csv(data_dir / "turbines.csv")}
    patterns = {row["pattern_id"]: row for row in read_csv(data_dir / "route_patterns.csv")}
    tasks = {row["task_id"]: row for row in read_csv(data_dir / "work_orders.csv")}
    tech_pool = read_csv(data_dir / "technician_pool.csv")
    spare_inventory = read_csv(data_dir / "spare_inventory.csv")
    string_rules = read_csv(data_dir / "string_opportunity_rules.csv")
    string_daily_limits = read_csv(data_dir / "string_daily_limits.csv")
    route_turnaround_rules = read_csv(data_dir / "route_turnaround_rules.csv")
    vessel_sailing_limits = {row["vessel_id"]: row for row in read_csv(data_dir / "vessel_sailing_limits.csv")}
    patterns_by_day_vessel: dict[tuple[int, str], list[dict[str, str]]] = defaultdict(list)
    for pattern in patterns.values():
        patterns_by_day_vessel[(i(pattern, "day"), pattern["vessel_id"])].append(pattern)
    return {
        "config": config,
        "vessels": vessels,
        "turbines": turbines,
        "patterns": patterns,
        "tasks": tasks,
        "tech_pool": tech_pool,
        "spare_inventory": spare_inventory,
        "string_rules": string_rules,
        "string_daily_limits": string_daily_limits,
        "route_turnaround_rules": route_turnaround_rules,
        "vessel_sailing_limits": vessel_sailing_limits,
        "patterns_by_day_vessel": patterns_by_day_vessel,
    }


def parse_solution(solution_path: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    required = ["record_type", "day", "vessel_id", "pattern_id", "task_id"]
    route_rows: list[dict[str, Any]] = []
    work_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return route_rows, work_rows, [f"Solution columns must be exactly {required}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in required):
                continue
            record_type = (row.get("record_type") or "").strip().lower()
            vessel_id = (row.get("vessel_id") or "").strip()
            pattern_id = (row.get("pattern_id") or "").strip()
            task_id = (row.get("task_id") or "").strip()
            try:
                day = int(float((row.get("day") or "").strip()))
            except Exception:
                errors.append(f"Line {line_no}: day must be an integer")
                continue
            parsed = {
                "record_type": record_type,
                "day": day,
                "vessel_id": vessel_id,
                "pattern_id": pattern_id,
                "task_id": task_id,
                "_line_no": line_no,
            }
            if record_type == "route":
                route_rows.append(parsed)
            elif record_type == "work":
                work_rows.append(parsed)
            else:
                errors.append(f"Line {line_no}: record_type must be route or work")
    return route_rows, work_rows, errors


def selected_work_hours(tasks: list[dict[str, str]], saving: float) -> float:
    by_turbine: dict[str, list[dict[str, str]]] = defaultdict(list)
    for task in tasks:
        by_turbine[task["turbine_id"]].append(task)
    total = sum(f(task, "duration_hours") for task in tasks)
    saved = sum(max(0, len(rows) - 1) * saving for rows in by_turbine.values())
    return total - saved


def skill_mix_headcount(tasks: list[dict[str, str]]) -> int:
    max_by_skill: dict[str, int] = defaultdict(int)
    for task in tasks:
        max_by_skill[task["skill"]] = max(max_by_skill[task["skill"]], i(task, "technicians_required"))
    return sum(max_by_skill.values())


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    planning_days = int(config["planning_days"])
    saving = float(config["co_visit_setup_saving_hours"])
    vessels = data["vessels"]
    tasks = data["tasks"]
    patterns = data["patterns"]
    route_rows, work_rows, errors = parse_solution(solution_path)

    selected_routes: dict[tuple[int, str], dict[str, str]] = {}
    route_cost = 0.0
    for row in route_rows:
        line_no = row["_line_no"]
        day = row["day"]
        vessel_id = row["vessel_id"]
        pattern_id = row["pattern_id"]
        if row["task_id"]:
            errors.append(f"Line {line_no}: route rows must leave task_id blank")
        if day < 1 or day > planning_days:
            errors.append(f"Line {line_no}: day {day} is outside the planning horizon")
            continue
        if vessel_id not in vessels:
            errors.append(f"Line {line_no}: unknown vessel_id {vessel_id}")
            continue
        if pattern_id not in patterns:
            errors.append(f"Line {line_no}: unknown pattern_id {pattern_id}")
            continue
        pattern = patterns[pattern_id]
        if i(pattern, "day") != day or pattern["vessel_id"] != vessel_id:
            errors.append(f"Line {line_no}: pattern {pattern_id} is not available for {vessel_id} on day {day}")
            continue
        key = (day, vessel_id)
        if key in selected_routes:
            errors.append(f"Line {line_no}: vessel {vessel_id} has more than one route on day {day}")
            continue
        selected_routes[key] = pattern
        route_cost += f(pattern, "route_cost")

    assigned_tasks: dict[str, dict[str, Any]] = {}
    tasks_by_vessel_day: dict[tuple[int, str], list[dict[str, str]]] = defaultdict(list)
    task_context: dict[str, tuple[int, str]] = {}
    for row in work_rows:
        line_no = row["_line_no"]
        day = row["day"]
        vessel_id = row["vessel_id"]
        task_id = row["task_id"]
        if day < 1 or day > planning_days:
            errors.append(f"Line {line_no}: day {day} is outside the planning horizon")
            continue
        if vessel_id not in vessels:
            errors.append(f"Line {line_no}: unknown vessel_id {vessel_id}")
            continue
        if task_id not in tasks:
            errors.append(f"Line {line_no}: unknown task_id {task_id}")
            continue
        if task_id in assigned_tasks:
            errors.append(f"Line {line_no}: task {task_id} is assigned more than once")
            continue
        route = selected_routes.get((day, vessel_id))
        if row["pattern_id"] and (route is None or row["pattern_id"] != route["pattern_id"]):
            errors.append(f"Line {line_no}: work row pattern_id must match the selected route for the vessel-day")
            continue
        task = tasks[task_id]
        if day < i(task, "earliest_day") or day > i(task, "latest_day"):
            errors.append(f"Line {line_no}: task {task_id} is outside its allowable day window")
        if route is None:
            errors.append(f"Line {line_no}: task {task_id} has no selected route for {vessel_id} on day {day}")
        else:
            covered = split_turbines(route["covered_turbines"])
            if task["turbine_id"] not in covered:
                errors.append(f"Line {line_no}: route {route['pattern_id']} does not cover turbine {task['turbine_id']}")
            if not capability_ok(task["required_capability"], route["capability"]):
                errors.append(
                    f"Line {line_no}: route {route['pattern_id']} lacks {task['required_capability']} capability"
                )
            if f(route, "access_score") + EPS < f(task, "min_access_score"):
                errors.append(
                    f"Line {line_no}: route {route['pattern_id']} access score is too low for task {task_id}"
                )
        assigned_tasks[task_id] = row
        tasks_by_vessel_day[(day, vessel_id)].append(task)
        task_context[task_id] = (day, vessel_id)

    for task_id, task in tasks.items():
        if to_bool(task["mandatory"]) and task_id not in assigned_tasks:
            errors.append(f"Mandatory task {task_id} is missing")

    string_day_counts: dict[tuple[str, int], dict[str, int]] = defaultdict(lambda: {"mandatory": 0, "total": 0})
    for task_id, context in assigned_tasks.items():
        task = tasks[task_id]
        day = context["day"]
        string_id = data["turbines"][task["turbine_id"]]["string_id"]
        string_day_counts[(string_id, day)]["total"] += 1
        if to_bool(task["mandatory"]):
            string_day_counts[(string_id, day)]["mandatory"] += 1
    for row in data["string_daily_limits"]:
        string_id = row["string_id"]
        max_mandatory = i(row, "max_mandatory_tasks_per_day")
        max_total = i(row, "max_total_tasks_per_day")
        for day in range(1, planning_days + 1):
            counts = string_day_counts[(string_id, day)]
            if counts["mandatory"] > max_mandatory:
                errors.append(
                    f"String {string_id} has {counts['mandatory']} mandatory tasks on day {day}, above limit {max_mandatory}"
                )
            if counts["total"] > max_total:
                errors.append(
                    f"String {string_id} has {counts['total']} total tasks on day {day}, above limit {max_total}"
                )

    selected_pattern_ids = {route["pattern_id"] for route in selected_routes.values()}
    for row in data["route_turnaround_rules"]:
        if row["previous_pattern_id"] in selected_pattern_ids and row["next_pattern_id"] in selected_pattern_ids:
            previous = patterns[row["previous_pattern_id"]]
            next_pattern = patterns[row["next_pattern_id"]]
            if previous["vessel_id"] == next_pattern["vessel_id"] and i(next_pattern, "day") == i(previous, "day") + 1:
                errors.append(
                    f"Route turnaround {row['previous_pattern_id']}->{row['next_pattern_id']} needs {row['min_rest_hours']} rest hours"
                )

    for vessel_id, vessel in vessels.items():
        sailing_days = sum(1 for day in range(1, planning_days + 1) if (day, vessel_id) in selected_routes)
        sailing_limit = data["vessel_sailing_limits"].get(vessel_id)
        if sailing_limit is not None and sailing_days > i(sailing_limit, "max_sailing_days"):
            errors.append(
                f"Vessel {vessel_id} sails {sailing_days} days, above weekly limit {sailing_limit['max_sailing_days']}"
            )
        limit = f(vessel, "two_day_fatigue_limit")
        for day in range(1, planning_days):
            fatigue = 0.0
            for check_day in (day, day + 1):
                route = selected_routes.get((check_day, vessel_id))
                if route is not None:
                    fatigue += f(route, "fatigue_units")
            if fatigue > limit + EPS:
                errors.append(
                    f"Vessel {vessel_id} has {fatigue:.4f} fatigue units over days {day}-{day + 1}, above limit {limit}"
                )

    for (day, vessel_id), group in tasks_by_vessel_day.items():
        route = selected_routes.get((day, vessel_id))
        if route is None:
            continue
        vessel = vessels[vessel_id]
        work_hours = selected_work_hours(group, saving)
        if work_hours > f(route, "work_hour_capacity") + EPS:
            errors.append(
                f"{vessel_id} day {day} uses {work_hours:.4f} work hours, above route capacity {route['work_hour_capacity']}"
            )
        headcount = skill_mix_headcount(group)
        if headcount > i(vessel, "technician_berths"):
            errors.append(
                f"{vessel_id} day {day} needs {headcount} skill-mix technicians, above berths {vessel['technician_berths']}"
            )
        deck_units = sum(i(task, "spare_units") for task in group)
        if deck_units > i(vessel, "deck_spare_units"):
            errors.append(
                f"{vessel_id} day {day} stages {deck_units} spare units, above deck limit {vessel['deck_spare_units']}"
            )

    spare_used: dict[tuple[int, str], int] = defaultdict(int)
    tech_hours: dict[tuple[int, str], float] = defaultdict(float)
    for task_id in assigned_tasks:
        task = tasks[task_id]
        day, _vessel_id = task_context[task_id]
        spare_type = task["spare_type"]
        if spare_type != "none":
            spare_used[(day, spare_type)] += i(task, "spare_units")
        tech_hours[(day, task["skill"])] += f(task, "duration_hours") * i(task, "technicians_required")

    inventory = {(i(row, "day"), row["spare_type"]): i(row, "available_units") for row in data["spare_inventory"]}
    for key, used in spare_used.items():
        available = inventory.get(key, 0)
        if used > available:
            errors.append(f"Day {key[0]} uses {used} units of {key[1]}, above staged inventory {available}")

    overtime_cost = 0.0
    overtime_by_day_skill: dict[str, float] = {}
    for row in data["tech_pool"]:
        key = (i(row, "day"), row["skill"])
        used = tech_hours.get(key, 0.0)
        regular = f(row, "regular_hours")
        overtime = max(0.0, used - regular)
        if overtime > f(row, "overtime_hours") + EPS:
            errors.append(
                f"Day {key[0]} skill {key[1]} uses {used:.4f} technician-hours, above regular plus overtime"
            )
        overtime_cost += overtime * f(row, "overtime_cost_per_hour")
        overtime_by_day_skill[f"{key[0]}:{key[1]}"] = overtime

    late_penalty = 0.0
    downtime_cost = 0.0
    for task_id, row in assigned_tasks.items():
        task = tasks[task_id]
        late_days = max(0, row["day"] - i(task, "due_day"))
        late_penalty += late_days * f(task, "lateness_penalty_per_day")
        if to_bool(task["mandatory"]):
            downtime_cost += max(0, row["day"] - i(task, "earliest_day") + 1) * f(task, "downtime_cost_per_day")

    deferral_penalty = 0.0
    for task_id, task in tasks.items():
        if not to_bool(task["mandatory"]) and task_id not in assigned_tasks:
            deferral_penalty += f(task, "deferral_penalty")

    mandatory_anchor = {
        (task["turbine_id"], *task_context[task_id])
        for task_id, task in tasks.items()
        if task_id in assigned_tasks and to_bool(task["mandatory"])
    }
    opportunity_credit = 0.0
    same_turbine_opportunity_credit = 0.0
    for task_id, task in tasks.items():
        if task_id not in assigned_tasks or to_bool(task["mandatory"]):
            continue
        key = (task["turbine_id"], *task_context[task_id])
        if key in mandatory_anchor:
            same_turbine_opportunity_credit += f(task, "opportunity_credit")

    string_opportunity_credit = 0.0
    turbines = data["turbines"]
    for rule in data["string_rules"]:
        anchor_id = rule["anchor_task_id"]
        if anchor_id not in assigned_tasks:
            continue
        anchor_day, _anchor_vessel = task_context[anchor_id]
        eligible_types = split_values(rule["eligible_task_types"])
        count = 0
        for task_id, task in tasks.items():
            if task_id == anchor_id or task_id not in assigned_tasks:
                continue
            day, _vessel = task_context[task_id]
            if day != anchor_day:
                continue
            turbine = turbines[task["turbine_id"]]
            if turbine["string_id"] != rule["string_id"]:
                continue
            if task["task_type"] not in eligible_types:
                continue
            count += 1
        string_opportunity_credit += min(count, i(rule, "max_credit_tasks")) * f(rule, "credit_per_task")

    opportunity_credit = same_turbine_opportunity_credit + string_opportunity_credit

    feasible = not errors
    objective = route_cost + late_penalty + downtime_cost + deferral_penalty + overtime_cost - opportunity_credit
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective if feasible else None,
        "score": objective if feasible else None,
        "objective_terms": {
            "route_cost": route_cost,
            "late_penalty": late_penalty,
            "downtime_cost": downtime_cost,
            "deferral_penalty": deferral_penalty,
            "overtime_cost": overtime_cost,
            "same_turbine_opportunity_credit": same_turbine_opportunity_credit,
            "string_opportunity_credit": string_opportunity_credit,
            "opportunity_credit": opportunity_credit,
        },
        "selected_route_count": len(selected_routes),
        "assigned_task_count": len(assigned_tasks),
        "overtime_by_day_skill": overtime_by_day_skill,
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

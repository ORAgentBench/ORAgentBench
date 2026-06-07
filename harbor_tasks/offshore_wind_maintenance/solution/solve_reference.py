#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))
from evaluate_solution import (
    DEFAULT_ENV_DIR,
    EPS,
    capability_ok,
    f,
    i,
    load_data,
    selected_work_hours,
    split_turbines,
    to_bool,
    validate_and_score,
)


def feasible_assignment_patterns(data: dict[str, Any]) -> dict[tuple[str, int, str], list[str]]:
    feasible: dict[tuple[str, int, str], list[str]] = defaultdict(list)
    for task_id, task in data["tasks"].items():
        for pattern_id, pattern in data["patterns"].items():
            day = i(pattern, "day")
            vessel_id = pattern["vessel_id"]
            if day < i(task, "earliest_day") or day > i(task, "latest_day"):
                continue
            if task["turbine_id"] not in split_turbines(pattern["covered_turbines"]):
                continue
            if not capability_ok(task["required_capability"], pattern["capability"]):
                continue
            if f(pattern, "access_score") + EPS < f(task, "min_access_score"):
                continue
            feasible[(task_id, day, vessel_id)].append(pattern_id)
    return feasible


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    saving = float(config["co_visit_setup_saving_hours"])
    tasks = data["tasks"]
    vessels = data["vessels"]
    patterns = data["patterns"]
    feasible = feasible_assignment_patterns(data)

    all_days = list(range(1, int(config["planning_days"]) + 1))
    skills = sorted({task["skill"] for task in tasks.values()})
    vessel_days = sorted({(i(pattern, "day"), pattern["vessel_id"]) for pattern in patterns.values()})

    model = Model("offshore_wind_maintenance_reference")
    if quiet:
        model.hideOutput()
    if time_limit is not None:
        model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    x = {
        pattern_id: model.addVar(vtype="B", name=f"x[{pattern_id}]")
        for pattern_id in patterns
    }
    y_keys = sorted(feasible)
    y = {
        key: model.addVar(vtype="B", name=f"y[{key[0]},{key[1]},{key[2]}]")
        for key in y_keys
    }
    turbine_visit_keys = sorted(
        {
            (task["turbine_id"], day, vessel_id)
            for task_id, day, vessel_id in y_keys
            for task in [tasks[task_id]]
        }
    )
    z = {
        key: model.addVar(vtype="B", name=f"z[{key[0]},{key[1]},{key[2]}]")
        for key in turbine_visit_keys
    }
    headcount = {
        (day, vessel_id, skill): model.addVar(lb=0.0, name=f"headcount[{day},{vessel_id},{skill}]")
        for day, vessel_id in vessel_days
        for skill in skills
    }
    overtime = {
        (i(row, "day"), row["skill"]): model.addVar(lb=0.0, name=f"overtime[{row['day']},{row['skill']}]")
        for row in data["tech_pool"]
    }

    for day, vessel_id in vessel_days:
        available = [
            pattern_id
            for pattern_id, pattern in patterns.items()
            if i(pattern, "day") == day and pattern["vessel_id"] == vessel_id
        ]
        model.addCons(quicksum(x[pattern_id] for pattern_id in available) <= 1, name=f"one_route[{day},{vessel_id}]")

    for row in data["route_turnaround_rules"]:
        previous_id = row["previous_pattern_id"]
        next_id = row["next_pattern_id"]
        if previous_id in x and next_id in x:
            previous = patterns[previous_id]
            next_pattern = patterns[next_id]
            if previous["vessel_id"] == next_pattern["vessel_id"] and i(next_pattern, "day") == i(previous, "day") + 1:
                model.addCons(x[previous_id] + x[next_id] <= 1, name=f"route_turnaround[{previous_id},{next_id}]")

    for vessel_id, vessel in vessels.items():
        sailing_limit = data["vessel_sailing_limits"].get(vessel_id)
        if sailing_limit is not None:
            model.addCons(
                quicksum(
                    x[pattern_id]
                    for pattern_id, pattern in patterns.items()
                    if pattern["vessel_id"] == vessel_id
                )
                <= i(sailing_limit, "max_sailing_days"),
                name=f"vessel_sailing_limit[{vessel_id}]",
            )
        for day in range(1, int(config["planning_days"])):
            pattern_terms = [
                f(pattern, "fatigue_units") * x[pattern_id]
                for pattern_id, pattern in patterns.items()
                if pattern["vessel_id"] == vessel_id and i(pattern, "day") in {day, day + 1}
            ]
            if pattern_terms:
                model.addCons(
                    quicksum(pattern_terms) <= f(vessel, "two_day_fatigue_limit"),
                    name=f"fatigue[{vessel_id},{day}]",
                )

    y_by_task: dict[str, list[Any]] = defaultdict(list)
    y_by_vessel_day: dict[tuple[int, str], list[tuple[str, int, str]]] = defaultdict(list)
    y_by_turbine_day_vessel: dict[tuple[str, int, str], list[tuple[str, int, str]]] = defaultdict(list)
    for key, var in y.items():
        task_id, day, vessel_id = key
        y_by_task[task_id].append(var)
        y_by_vessel_day[(day, vessel_id)].append(key)
        y_by_turbine_day_vessel[(tasks[task_id]["turbine_id"], day, vessel_id)].append(key)
        model.addCons(
            var <= quicksum(x[pattern_id] for pattern_id in feasible[key]),
            name=f"covered_by_route[{task_id},{day},{vessel_id}]",
        )

    for task_id, task in tasks.items():
        terms = y_by_task.get(task_id, [])
        if to_bool(task["mandatory"]):
            model.addCons(quicksum(terms) == 1, name=f"mandatory[{task_id}]")
        elif terms:
            model.addCons(quicksum(terms) <= 1, name=f"optional_once[{task_id}]")

    for row in data["string_daily_limits"]:
        string_id = row["string_id"]
        for day in all_days:
            string_day_keys = [
                key for key in y
                if key[1] == day and data["turbines"][tasks[key[0]]["turbine_id"]]["string_id"] == string_id
            ]
            mandatory_keys = [key for key in string_day_keys if to_bool(tasks[key[0]]["mandatory"])]
            if mandatory_keys:
                model.addCons(
                    quicksum(y[key] for key in mandatory_keys) <= i(row, "max_mandatory_tasks_per_day"),
                    name=f"string_mandatory_limit[{string_id},{day}]",
                )
            if string_day_keys:
                model.addCons(
                    quicksum(y[key] for key in string_day_keys) <= i(row, "max_total_tasks_per_day"),
                    name=f"string_total_limit[{string_id},{day}]",
                )

    for visit_key, keys in y_by_turbine_day_vessel.items():
        visit = z[visit_key]
        for key in keys:
            model.addCons(y[key] <= visit, name=f"visit_lb[{key[0]},{key[1]},{key[2]}]")
        model.addCons(visit <= quicksum(y[key] for key in keys), name=f"visit_ub[{visit_key[0]},{visit_key[1]},{visit_key[2]}]")

    for day, vessel_id in vessel_days:
        keys = y_by_vessel_day.get((day, vessel_id), [])
        if not keys:
            continue
        selected_capacity = quicksum(
            f(pattern, "work_hour_capacity") * x[pattern_id]
            for pattern_id, pattern in patterns.items()
            if i(pattern, "day") == day and pattern["vessel_id"] == vessel_id
        )
        task_hours = quicksum(f(tasks[task_id], "duration_hours") * y[key] for key in keys for task_id in [key[0]])
        saved_hours = saving * quicksum(
            quicksum(y[key] for key in grouped_keys) - z[visit_key]
            for visit_key, grouped_keys in y_by_turbine_day_vessel.items()
            if visit_key[1] == day and visit_key[2] == vessel_id
        )
        model.addCons(task_hours - saved_hours <= selected_capacity, name=f"work_hours[{day},{vessel_id}]")

        model.addCons(
            quicksum(i(tasks[task_id], "spare_units") * y[key] for key in keys for task_id in [key[0]])
            <= i(vessels[vessel_id], "deck_spare_units"),
            name=f"deck_spares[{day},{vessel_id}]",
        )
        for key in keys:
            task_id, _day, _vessel_id = key
            skill = tasks[task_id]["skill"]
            model.addCons(
                headcount[(day, vessel_id, skill)] >= i(tasks[task_id], "technicians_required") * y[key],
                name=f"skill_headcount[{task_id},{day},{vessel_id}]",
            )
        model.addCons(
            quicksum(headcount[(day, vessel_id, skill)] for skill in skills) <= i(vessels[vessel_id], "technician_berths"),
            name=f"berths[{day},{vessel_id}]",
        )

    inventory = {(i(row, "day"), row["spare_type"]): i(row, "available_units") for row in data["spare_inventory"]}
    for day in all_days:
        spare_types = sorted({key[1] for key in inventory if key[0] == day})
        for spare_type in spare_types:
            terms = [
                i(tasks[task_id], "spare_units") * var
                for (task_id, task_day, _vessel_id), var in y.items()
                if task_day == day and tasks[task_id]["spare_type"] == spare_type
            ]
            if terms:
                model.addCons(quicksum(terms) <= inventory[(day, spare_type)], name=f"inventory[{day},{spare_type}]")

    for row in data["tech_pool"]:
        day = i(row, "day")
        skill = row["skill"]
        used = quicksum(
            f(tasks[task_id], "duration_hours") * i(tasks[task_id], "technicians_required") * var
            for (task_id, task_day, _vessel_id), var in y.items()
            if task_day == day and tasks[task_id]["skill"] == skill
        )
        model.addCons(used <= f(row, "regular_hours") + overtime[(day, skill)], name=f"tech_pool[{day},{skill}]")
        model.addCons(overtime[(day, skill)] <= f(row, "overtime_hours"), name=f"overtime_limit[{day},{skill}]")

    same_turbine_credit_terms = []
    optional_task_ids = [task_id for task_id, task in tasks.items() if not to_bool(task["mandatory"])]
    for opt_id in optional_task_ids:
        opt = tasks[opt_id]
        for mand_id, mand in tasks.items():
            if not to_bool(mand["mandatory"]) or mand["turbine_id"] != opt["turbine_id"]:
                continue
            for day in all_days:
                for vessel_id in vessels:
                    opt_key = (opt_id, day, vessel_id)
                    mand_key = (mand_id, day, vessel_id)
                    if opt_key not in y or mand_key not in y:
                        continue
                    anchored = model.addVar(vtype="B", name=f"anchored[{opt_id},{mand_id},{day},{vessel_id}]")
                    model.addCons(anchored <= y[opt_key])
                    model.addCons(anchored <= y[mand_key])
                    model.addCons(anchored >= y[opt_key] + y[mand_key] - 1)
                    same_turbine_credit_terms.append(f(opt, "opportunity_credit") * anchored)

    string_credit_terms = []
    turbines = data["turbines"]
    for rule in data["string_rules"]:
        anchor_id = rule["anchor_task_id"]
        if anchor_id not in tasks:
            continue
        eligible_types = {item.strip() for item in rule["eligible_task_types"].split(";") if item.strip()}
        for day in all_days:
            anchor_terms = [y[(anchor_id, day, vessel_id)] for vessel_id in vessels if (anchor_id, day, vessel_id) in y]
            if not anchor_terms:
                continue
            credited_vars = []
            for task_id, task in tasks.items():
                if task_id == anchor_id or task["task_type"] not in eligible_types:
                    continue
                if turbines[task["turbine_id"]]["string_id"] != rule["string_id"]:
                    continue
                target_terms = [y[(task_id, day, vessel_id)] for vessel_id in vessels if (task_id, day, vessel_id) in y]
                if not target_terms:
                    continue
                credited = model.addVar(vtype="B", name=f"string_credit[{rule['rule_id']},{task_id},{day}]")
                model.addCons(credited <= quicksum(anchor_terms))
                model.addCons(credited <= quicksum(target_terms))
                model.addCons(credited >= quicksum(anchor_terms) + quicksum(target_terms) - 1)
                credited_vars.append(credited)
                string_credit_terms.append(f(rule, "credit_per_task") * credited)
            if credited_vars:
                model.addCons(
                    quicksum(credited_vars) <= i(rule, "max_credit_tasks"),
                    name=f"string_credit_cap[{rule['rule_id']},{day}]",
                )

    route_cost = quicksum(f(pattern, "route_cost") * x[pattern_id] for pattern_id, pattern in patterns.items())
    late_penalty = quicksum(
        max(0, day - i(tasks[task_id], "due_day")) * f(tasks[task_id], "lateness_penalty_per_day") * var
        for (task_id, day, _vessel_id), var in y.items()
    )
    downtime_cost = quicksum(
        max(0, day - i(tasks[task_id], "earliest_day") + 1) * f(tasks[task_id], "downtime_cost_per_day") * var
        for (task_id, day, _vessel_id), var in y.items()
        if to_bool(tasks[task_id]["mandatory"])
    )
    deferral_penalty = quicksum(
        f(tasks[task_id], "deferral_penalty") * (1 - quicksum(y_by_task.get(task_id, [])))
        for task_id in optional_task_ids
    )
    overtime_cost = quicksum(
        overtime[(i(row, "day"), row["skill"])] * f(row, "overtime_cost_per_hour")
        for row in data["tech_pool"]
    )
    opportunity_credit = (
        (quicksum(same_turbine_credit_terms) if same_turbine_credit_terms else 0)
        + (quicksum(string_credit_terms) if string_credit_terms else 0)
    )
    model.setObjective(
        route_cost + late_penalty + downtime_cost + deferral_penalty + overtime_cost - opportunity_credit,
        "minimize",
    )
    model.optimize()

    status = model.getStatus()
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} or model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible solution. Status: {status}")

    selected_pattern_ids = [pattern_id for pattern_id in sorted(patterns) if model.getVal(x[pattern_id]) > 0.5]
    selected_work = [key for key in sorted(y) if model.getVal(y[key]) > 0.5]

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", newline="") as fobj:
            writer = csv.DictWriter(fobj, fieldnames=["record_type", "day", "vessel_id", "pattern_id", "task_id"])
            writer.writeheader()
            for pattern_id in selected_pattern_ids:
                pattern = patterns[pattern_id]
                writer.writerow(
                    {
                        "record_type": "route",
                        "day": i(pattern, "day"),
                        "vessel_id": pattern["vessel_id"],
                        "pattern_id": pattern_id,
                        "task_id": "",
                    }
                )
            for task_id, day, vessel_id in selected_work:
                writer.writerow(
                    {
                        "record_type": "work",
                        "day": day,
                        "vessel_id": vessel_id,
                        "pattern_id": "",
                        "task_id": task_id,
                    }
                )

    result: dict[str, Any] = {
        "status": status,
        "objective": float(model.getObjVal()),
        "best_bound": float(model.getDualbound()),
        "gap": float(model.getGap()),
        "selected_routes": len(selected_pattern_ids),
        "assigned_tasks": len(selected_work),
    }
    if output is not None:
        result["evaluation"] = validate_and_score(output, env_dir)
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import random
import tempfile
import time
from collections import defaultdict
from copy import deepcopy
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    batch_timing,
    evaluate,
    f,
    flag,
    load_data,
)


def ceil5(value: float) -> int:
    return int(math.ceil(value / 5.0) * 5)


def compatible_rooms(data: dict[str, Any], case: dict[str, Any]) -> list[str]:
    rule = data["rules"][case["specialty"]]
    allowed = {part.strip() for part in str(rule["allowed_service_lines"]).split(",")}
    rooms = []
    for room_id, room in data["rooms"].items():
        if room["service_line"] not in allowed:
            continue
        if flag(case, "robot_required") and not flag(room, "robot_ready"):
            continue
        if flag(case, "implant_case") and not flag(room, "implant_storage"):
            continue
        rooms.append(room_id)
    return rooms


def build_case_schedule(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    room_next = {room_id: f(room, "open_min") for room_id, room in data["rooms"].items()}
    plan: dict[str, dict[str, Any]] = {}
    ordered = sorted(
        data["cases"].items(),
        key=lambda item: (
            int(item[1]["priority"]),
            f(item[1], "target_start_min"),
            -f(item[1], "cancel_penalty"),
            item[0],
        ),
    )
    for case_id, case in ordered:
        best: tuple[float, float, str, int] | None = None
        for room_id in compatible_rooms(data, case):
            room = data["rooms"][room_id]
            start = ceil5(max(f(case, "release_min"), f(case, "target_start_min") - 20, room_next[room_id]))
            end = start + f(case, "duration_min")
            turnover = max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
            overtime = max(0.0, end + turnover - f(room, "close_min"))
            delay = max(0.0, start - f(case, "target_start_min"))
            score = delay * f(case, "delay_penalty_per_min") + overtime * f(data["config"], "room_overtime_weight")
            if start > f(case, "latest_start_min") and not flag(case, "mandatory"):
                score += 1800.0 + (start - f(case, "latest_start_min")) * 11.0
            candidate = (score, overtime, room_id, int(start))
            if best is None or candidate < best:
                best = candidate
        if best is None:
            plan[case_id] = {"scheduled": 0, "room_id": "", "start_min": ""}
            continue
        _score, overtime, room_id, start = best
        delay = max(0.0, start - f(case, "target_start_min"))
        if overtime > f(data["config"], "max_room_overtime_min") or delay > f(data["config"], "max_open_case_delay_min"):
            plan[case_id] = {"scheduled": 0, "room_id": "", "start_min": ""}
            continue
        plan[case_id] = {"scheduled": 1, "room_id": room_id, "start_min": start}
        room = data["rooms"][room_id]
        room_next[room_id] = start + f(case, "duration_min") + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
    return plan


def case_interval(data: dict[str, Any], case_id: str, row: dict[str, Any]) -> tuple[float, float]:
    case = data["cases"][case_id]
    room = data["rooms"][row["room_id"]]
    start = row["start_min"]
    end = start + f(case, "duration_min") + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
    return start, end


def intervals_overlap(left: tuple[float, float], right: tuple[float, float]) -> bool:
    return max(left[0], right[0]) < min(left[1], right[1]) - 1e-7


def feasible_case_starts(data: dict[str, Any], case_id: str, room_id: str) -> list[int]:
    case = data["cases"][case_id]
    room = data["rooms"][room_id]
    duration = f(case, "duration_min")
    turnover = max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
    earliest = int(math.ceil(max(f(case, "release_min"), f(room, "open_min")) / 5.0) * 5)
    latest = int(
        math.floor(
            min(
                f(case, "target_start_min") + f(data["config"], "max_open_case_delay_min"),
                f(room, "close_min") + f(data["config"], "max_room_overtime_min") - duration - turnover,
            )
            / 5.0
        )
        * 5
    )
    starts = list(range(earliest, latest + 1, 5))
    starts.sort(key=lambda value: (abs(value - f(case, "target_start_min")), value))
    return starts


def case_model_components(data: dict[str, Any]) -> tuple[Model, list[dict[str, Any]], dict[int, Any]]:
    model = Model("sterile_processing_case_interval_schedule")
    model.hideOutput()
    options: list[dict[str, Any]] = []
    x: dict[int, Any] = {}
    for case_id, case in sorted(data["cases"].items()):
        for room_id in compatible_rooms(data, case):
            room = data["rooms"][room_id]
            for start in feasible_case_starts(data, case_id, room_id):
                cart_choices = cart_window_choices(data, case_id, room_id, start)
                if set(cart_choices) != set(data["scenarios"]):
                    continue
                end = start + f(case, "duration_min") + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
                delay = max(0.0, start - f(case, "target_start_min"))
                overtime = max(0.0, end - f(room, "close_min"))
                required_trays = sum(qty for (req_case, _tray), qty in data["requirements"].items() if req_case == case_id)
                option = {
                    "case_id": case_id,
                    "room_id": room_id,
                    "start": int(start),
                    "end": end,
                    "delay": delay,
                    "overtime": overtime,
                    "required_trays": required_trays,
                    "cart_choices": cart_choices,
                }
                idx = len(options)
                options.append(option)
                x[idx] = model.addVar(vtype="B", name=f"place[{idx}]")

    by_case: dict[str, list[int]] = defaultdict(list)
    by_room: dict[str, list[int]] = defaultdict(list)
    for idx, option in enumerate(options):
        by_case[option["case_id"]].append(idx)
        by_room[option["room_id"]].append(idx)

    for case_id in data["cases"]:
        model.addCons(quicksum(x[idx] for idx in by_case.get(case_id, [])) <= 1.0, name=f"case_once[{case_id}]")

    step = int(data["config"].get("case_start_granularity_min", 5))
    for room_id, room_options in by_room.items():
        if not room_options:
            continue
        first = min(int(options[idx]["start"]) for idx in room_options)
        last = max(int(math.ceil(options[idx]["end"])) for idx in room_options)
        for t in range(first, last + step, step):
            covering = [idx for idx in room_options if options[idx]["start"] <= t < options[idx]["end"] - 1e-7]
            if covering:
                model.addCons(quicksum(x[idx] for idx in covering) <= 1.0, name=f"room_time[{room_id},{t}]")

    z: dict[tuple[int, str, str], Any] = {}
    window_usage: dict[tuple[str, str], list[tuple[Any, int]]] = defaultdict(list)
    for idx, option in enumerate(options):
        for scenario_id, choices in option["cart_choices"].items():
            scenario_vars = []
            for choice in choices:
                key = (idx, scenario_id, choice["window_id"])
                z[key] = model.addVar(vtype="B", name=f"cart_assign[{idx},{scenario_id},{choice['window_id']}]")
                scenario_vars.append(z[key])
                window_usage[(scenario_id, choice["window_id"])].append((z[key], int(option["required_trays"])))
            model.addCons(quicksum(scenario_vars) == x[idx], name=f"cart_choose[{idx},{scenario_id}]")

    windows_by_key = {(window["scenario_id"], window["window_id"]): window for window in data["cart_windows"]}
    for key, assigned in window_usage.items():
        window = windows_by_key[key]
        model.addCons(
            quicksum(var for var, _tray_sets in assigned) <= int(f(window, "max_cart_trips")),
            name=f"cart_trip_cap[{key[0]},{key[1]}]",
        )
        model.addCons(
            quicksum(tray_sets * var for var, tray_sets in assigned) <= int(f(window, "max_tray_sets")),
            name=f"cart_tray_cap[{key[0]},{key[1]}]",
        )

    objective_terms = []
    for case_id, case in data["cases"].items():
        scheduled = quicksum(x[idx] for idx in by_case.get(case_id, []))
        cancel_penalty = f(case, "cancel_penalty")
        if flag(case, "mandatory"):
            cancel_penalty += float(data["config"]["unserved_case_penalty_floor"])
        objective_terms.append(cancel_penalty * (1.0 - scheduled))
    for idx, option in enumerate(options):
        case = data["cases"][option["case_id"]]
        objective_terms.append(option["delay"] * f(case, "delay_penalty_per_min") * x[idx])
        objective_terms.append(option["overtime"] * float(data["config"]["room_overtime_weight"]) * x[idx])
    model.setObjective(quicksum(objective_terms), "minimize")
    return model, options, x


def cart_window_choices(data: dict[str, Any], case_id: str, room_id: str, start: int) -> dict[str, list[dict[str, Any]]]:
    route = next((route for route in data["routes"].values() if route["room_id"] == room_id), None)
    if route is None:
        return {}
    required_trays = sum(qty for (req_case, _tray), qty in data["requirements"].items() if req_case == case_id)
    latest = math.floor(
        min(
            start - f(route, "min_room_setup_buffer_min"),
            start - f(route, "travel_minutes") - f(route, "cart_load_minutes") - f(route, "room_settle_minutes"),
        )
    )
    earliest = math.ceil(max(0.0, start - f(route, "max_staging_lead_min")))
    if latest < earliest or latest < 0:
        return {}
    by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for window in data["cart_windows"]:
        if window["elevator_id"] != route["elevator_id"]:
            continue
        depart = int(math.floor(min(latest, f(window, "window_end_min") - 1)))
        begin = int(math.ceil(max(earliest, f(window, "window_start_min"))))
        if begin <= depart and required_trays <= int(f(window, "max_tray_sets")):
            by_scenario[window["scenario_id"]].append({"window_id": window["window_id"], "depart": depart})
    return dict(by_scenario)


def cart_window_possible(data: dict[str, Any], case_id: str, room_id: str, start: int) -> bool:
    return set(cart_window_choices(data, case_id, room_id, start)) == set(data["scenarios"])


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    model, _options, _x = case_model_components(data)
    return model


def model_case_schedule(data: dict[str, Any], time_limit: float) -> dict[str, dict[str, Any]] | None:
    model, options, x = case_model_components(data)
    model.setParam("limits/time", min(max(time_limit * 0.08, 8.0), 24.0))
    model.setParam("limits/gap", 0.02)
    model.optimize()
    if model.getNSols() == 0:
        return None
    plan = {case_id: {"scheduled": 0, "room_id": "", "start_min": ""} for case_id in data["cases"]}
    for idx, var in x.items():
        if model.getVal(var) < 0.5:
            continue
        option = options[idx]
        plan[option["case_id"]] = {
            "scheduled": 1,
            "room_id": option["room_id"],
            "start_min": int(option["start"]),
        }
    return plan


def room_placement_ok(
    data: dict[str, Any],
    plan: dict[str, dict[str, Any]],
    case_id: str,
    room_id: str,
    start: int,
    ignore: set[str] | None = None,
) -> bool:
    ignored = ignore or set()
    case = data["cases"][case_id]
    room = data["rooms"][room_id]
    end = start + f(case, "duration_min") + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
    interval = (start, end)
    for other_id, other in plan.items():
        if other_id in ignored or not other["scheduled"] or other["room_id"] != room_id:
            continue
        if intervals_overlap(interval, case_interval(data, other_id, other)):
            return False
    return True


def rough_placement_gain(data: dict[str, Any], case_id: str, room_id: str, start: int, removed: tuple[str, ...]) -> float:
    case = data["cases"][case_id]
    room = data["rooms"][room_id]
    end = start + f(case, "duration_min") + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
    delay = max(0.0, start - f(case, "target_start_min"))
    overtime = max(0.0, end - f(room, "close_min"))
    gain = f(case, "cancel_penalty") - delay * f(case, "delay_penalty_per_min") - overtime * f(data["config"], "room_overtime_weight")
    return gain - sum(f(data["cases"][case], "cancel_penalty") for case in removed)


def count_scheduled(plan: dict[str, dict[str, Any]]) -> int:
    return sum(1 for row in plan.values() if row["scheduled"])


def evaluate_case_plan(
    data: dict[str, Any],
    env_dir: Path,
    plan: dict[str, dict[str, Any]],
    scratch_path: Path,
) -> tuple[dict[str, Any], Path]:
    write_solution(scratch_path, solution_rows(data, plan))
    return evaluate(scratch_path, env_dir), scratch_path


def prune_to_evaluator_feasible(
    data: dict[str, Any],
    env_dir: Path,
    plan: dict[str, dict[str, Any]],
    scratch_path: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    repaired = deepcopy(plan)
    evaluation, _ = evaluate_case_plan(data, env_dir, repaired, scratch_path)
    for _ in range(len(repaired)):
        if evaluation.get("feasible"):
            break
        scheduled = [case_id for case_id, row in repaired.items() if row["scheduled"]]
        if not scheduled:
            break
        error_text = "\n".join(str(error) for error in evaluation.get("errors", []))
        offenders = [
            case_id
            for case_id in scheduled
            if f"case {case_id}".lower() in error_text.lower() or f"Case {case_id}" in error_text
        ]
        if not offenders:
            offenders = scheduled
        remove_case = min(
            offenders,
            key=lambda case_id: (
                f(data["cases"][case_id], "cancel_penalty"),
                -f(data["cases"][case_id], "duration_min"),
                case_id,
            ),
        )
        repaired[remove_case] = {"scheduled": 0, "room_id": "", "start_min": ""}
        evaluation, _ = evaluate_case_plan(data, env_dir, repaired, scratch_path)
    return repaired, evaluation


def deterministic_case_search(
    data: dict[str, Any],
    env_dir: Path,
    initial_plan: dict[str, dict[str, Any]],
    scratch_dir: Path,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    best_plan = deepcopy(initial_plan)
    scratch_path = scratch_dir / "case_search_solution.csv"
    best_eval, _ = evaluate_case_plan(data, env_dir, best_plan, scratch_path)
    if not best_eval.get("feasible"):
        return best_plan, best_eval

    for iteration in range(10):
        scheduled = [case_id for case_id, row in best_plan.items() if row["scheduled"]]
        unscheduled = [case_id for case_id, row in best_plan.items() if not row["scheduled"]]
        moves: list[tuple[float, str, str, str, int, tuple[str, ...]]] = []
        for case_id in unscheduled:
            for room_id in compatible_rooms(data, data["cases"][case_id]):
                for start in feasible_case_starts(data, case_id, room_id):
                    if room_placement_ok(data, best_plan, case_id, room_id, start):
                        moves.append((rough_placement_gain(data, case_id, room_id, start, ()), "add", case_id, room_id, start, ()))
        for case_id in unscheduled:
            for removed in scheduled:
                ignored = {removed}
                for room_id in compatible_rooms(data, data["cases"][case_id]):
                    for start in feasible_case_starts(data, case_id, room_id):
                        if room_placement_ok(data, best_plan, case_id, room_id, start, ignored):
                            moves.append(
                                (
                                    rough_placement_gain(data, case_id, room_id, start, (removed,)),
                                    "swap",
                                    case_id,
                                    room_id,
                                    start,
                                    (removed,),
                                )
                            )
                            break
        moves.sort(reverse=True)
        improved: tuple[float, dict[str, dict[str, Any]], dict[str, Any]] | None = None
        for _rough, _kind, case_id, room_id, start, removed_cases in moves[:450]:
            trial = deepcopy(best_plan)
            for removed in removed_cases:
                trial[removed] = {"scheduled": 0, "room_id": "", "start_min": ""}
            trial[case_id] = {"scheduled": 1, "room_id": room_id, "start_min": start}
            trial_eval, _ = evaluate_case_plan(data, env_dir, trial, scratch_path)
            if trial_eval.get("feasible") and trial_eval["objective"] < best_eval["objective"] - 1e-6:
                candidate = (trial_eval["objective"], trial, trial_eval)
                if improved is None or candidate[0] < improved[0]:
                    improved = candidate
        if improved is None:
            break
        _objective, best_plan, best_eval = improved
    return best_plan, best_eval


def randomized_case_search(
    data: dict[str, Any],
    env_dir: Path,
    initial_plan: dict[str, dict[str, Any]],
    initial_eval: dict[str, Any],
    scratch_dir: Path,
    deadline: float,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    best_plan = deepcopy(initial_plan)
    best_eval = dict(initial_eval)
    scratch_path = scratch_dir / "random_case_search_solution.csv"

    for seed in range(60):
        if time.time() >= deadline:
            break
        rng = random.Random(seed)
        current_plan = deepcopy(best_plan)
        current_eval = dict(best_eval)
        temperature = 50000.0
        for _step in range(500):
            if time.time() >= deadline:
                break
            trial = deepcopy(current_plan)
            scheduled = [case_id for case_id, row in trial.items() if row["scheduled"]]
            unscheduled = [case_id for case_id, row in trial.items() if not row["scheduled"]]
            move = rng.random()
            changed = False
            if move < 0.35 and unscheduled:
                changed = random_insert(data, trial, rng.choice(unscheduled), rng)
            elif move < 0.65 and scheduled:
                changed = random_reschedule(data, trial, rng.choice(scheduled), rng)
            elif move < 0.85 and scheduled and unscheduled:
                removed = rng.choice(scheduled)
                case_id = rng.choice(unscheduled)
                trial[removed] = {"scheduled": 0, "room_id": "", "start_min": ""}
                changed = random_insert(data, trial, case_id, rng)
            elif len(scheduled) >= 2 and unscheduled:
                for removed in rng.sample(scheduled, 2):
                    trial[removed] = {"scheduled": 0, "room_id": "", "start_min": ""}
                changed = random_insert(data, trial, rng.choice(unscheduled), rng)
            if not changed:
                temperature *= 0.985
                continue
            trial_eval, _ = evaluate_case_plan(data, env_dir, trial, scratch_path)
            if not trial_eval.get("feasible"):
                temperature *= 0.985
                continue
            delta = trial_eval["objective"] - current_eval["objective"]
            if delta < 0 or rng.random() < math.exp(-delta / max(temperature, 1.0)):
                current_plan = trial
                current_eval = trial_eval
                if current_eval["objective"] < best_eval["objective"] - 1e-6:
                    best_plan = deepcopy(current_plan)
                    best_eval = dict(current_eval)
            temperature *= 0.985
    return best_plan, best_eval


def insertion_option(
    data: dict[str, Any],
    plan: dict[str, dict[str, Any]],
    case_id: str,
) -> tuple[float, float, str, int] | None:
    best: tuple[float, float, str, int] | None = None
    for room_id in compatible_rooms(data, data["cases"][case_id]):
        for start in feasible_case_starts(data, case_id, room_id):
            if room_placement_ok(data, plan, case_id, room_id, start):
                delay_score = -abs(start - f(data["cases"][case_id], "target_start_min"))
                candidate = (rough_placement_gain(data, case_id, room_id, start, ()), delay_score, room_id, start)
                if best is None or candidate > best:
                    best = candidate
    return best


def repair_case_plan(
    data: dict[str, Any],
    plan: dict[str, dict[str, Any]],
    order: list[str],
) -> dict[str, dict[str, Any]]:
    while True:
        best: tuple[tuple[float, float, str, int], str] | None = None
        for case_id in order:
            if plan[case_id]["scheduled"]:
                continue
            option = insertion_option(data, plan, case_id)
            if option is not None and (best is None or option[:2] > best[0][:2]):
                best = (option, case_id)
        if best is None:
            break
        option, case_id = best
        plan[case_id] = {"scheduled": 1, "room_id": option[2], "start_min": int(option[3])}
    return plan


def destroy_repair_case_search(
    data: dict[str, Any],
    env_dir: Path,
    initial_plan: dict[str, dict[str, Any]],
    initial_eval: dict[str, Any],
    scratch_dir: Path,
    deadline: float,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    best_plan = deepcopy(initial_plan)
    best_eval = dict(initial_eval)
    scratch_path = scratch_dir / "destroy_repair_solution.csv"
    scheduled = [case_id for case_id, row in best_plan.items() if row["scheduled"]]
    ranked_removals = sorted(
        scheduled,
        key=lambda case_id: (
            f(data["cases"][case_id], "cancel_penalty") / max(f(data["cases"][case_id], "duration_min"), 1.0),
            f(data["cases"][case_id], "duration_min"),
            case_id,
        ),
    )
    orders = [
        sorted(data["cases"], key=lambda case_id: (-f(data["cases"][case_id], "cancel_penalty"), f(data["cases"][case_id], "duration_min"), case_id)),
        sorted(data["cases"], key=lambda case_id: (f(data["cases"][case_id], "duration_min"), -f(data["cases"][case_id], "cancel_penalty"), case_id)),
        sorted(data["cases"], key=lambda case_id: (int(data["cases"][case_id]["priority"]), -f(data["cases"][case_id], "cancel_penalty"), case_id)),
    ]
    removal_sets: list[tuple[str, ...]] = []
    for remove_count, limit in ((1, 26), (2, 22), (3, 16), (4, 10)):
        pool = ranked_removals[: min(limit, len(ranked_removals))]
        removal_sets.extend(itertools.combinations(pool, remove_count))

    incumbent_count = count_scheduled(best_plan)
    for removed_cases in removal_sets:
        if time.time() >= deadline:
            break
        for order in orders:
            if time.time() >= deadline:
                break
            trial = deepcopy(initial_plan)
            for case_id in removed_cases:
                trial[case_id] = {"scheduled": 0, "room_id": "", "start_min": ""}
            trial = repair_case_plan(data, trial, order)
            if count_scheduled(trial) < incumbent_count:
                continue
            trial_eval, _ = evaluate_case_plan(data, env_dir, trial, scratch_path)
            if trial_eval.get("feasible") and trial_eval["objective"] < best_eval["objective"] - 1e-6:
                best_plan = deepcopy(trial)
                best_eval = dict(trial_eval)
                incumbent_count = count_scheduled(best_plan)
    return best_plan, best_eval


def random_insert(data: dict[str, Any], plan: dict[str, dict[str, Any]], case_id: str, rng: random.Random) -> bool:
    if plan[case_id]["scheduled"]:
        return False
    options: list[tuple[str, int]] = []
    for room_id in compatible_rooms(data, data["cases"][case_id]):
        starts = feasible_case_starts(data, case_id, room_id)
        sample = rng.sample(starts, min(len(starts), 20)) if starts else []
        for start in sample:
            if room_placement_ok(data, plan, case_id, room_id, start):
                options.append((room_id, start))
    if not options:
        return False
    room_id, start = rng.choice(options)
    plan[case_id] = {"scheduled": 1, "room_id": room_id, "start_min": start}
    return True


def random_reschedule(data: dict[str, Any], plan: dict[str, dict[str, Any]], case_id: str, rng: random.Random) -> bool:
    if not plan[case_id]["scheduled"]:
        return False
    current = plan[case_id]
    options: list[tuple[str, int]] = []
    for room_id in compatible_rooms(data, data["cases"][case_id]):
        starts = feasible_case_starts(data, case_id, room_id)
        starts = sorted(starts, key=lambda value: abs(value - current["start_min"]))[:30]
        sample = rng.sample(starts, min(len(starts), 10)) if starts else []
        for start in sample:
            if room_placement_ok(data, plan, case_id, room_id, start, {case_id}):
                options.append((room_id, start))
    if not options:
        return False
    room_id, start = rng.choice(options)
    plan[case_id] = {"scheduled": 1, "room_id": room_id, "start_min": start}
    return True


def build_improved_case_schedule(
    data: dict[str, Any],
    env_dir: Path,
    time_limit: float,
) -> tuple[dict[str, dict[str, Any]], dict[str, Any], dict[str, Any]]:
    start_time = time.time()
    with tempfile.TemporaryDirectory(prefix="sterile_reference_") as temp_dir:
        scratch_dir = Path(temp_dir)
        model_seed = model_case_schedule(data, time_limit)
        initial_plan = model_seed or build_case_schedule(data)
        initial_eval, _ = evaluate_case_plan(data, env_dir, initial_plan, scratch_dir / "initial_model_seed.csv")
        if not initial_eval.get("feasible"):
            if model_seed is not None:
                initial_plan, initial_eval = prune_to_evaluator_feasible(
                    data,
                    env_dir,
                    initial_plan,
                    scratch_dir / "pruned_model_seed.csv",
                )
            if not initial_eval.get("feasible"):
                initial_plan = build_case_schedule(data)
        greedy_plan = build_case_schedule(data)
        greedy_eval, _ = evaluate_case_plan(data, env_dir_plan, scratch_dir / "greedy_seed.csv")
        if greedy_eval.get("feasible") and (
            not initial_eval.get("feasible") or float(greedy_eval["objective"]) < float(initial_eval["objective"])
        ):
            initial_plan, initial_eval = greedy_plan_eval
        best_plan, best_eval = deterministic_case_search(data, env_dir, initial_plan, scratch_dir)
        final_deadline = start_time + max(10.0, time_limit * 0.88)
        if time.time() < final_deadline:
            phase_deadline = min(final_deadline, time.time() + max(45.0, time_limit * 0.32))
            best_plan, best_eval = randomized_case_search(data, env_dir, best_plan, best_eval, scratch_dir, phase_deadline)
        if time.time() < final_deadline:
            phase_deadline = min(final_deadline, time.time() + max(25.0, time_limit * 0.18))
            best_plan, best_eval = destroy_repair_case_search(data, env_dir, best_plan, best_eval, scratch_dir, phase_deadline)
        if time.time() < final_deadline:
            phase_deadline = min(final_deadline, time.time() + max(45.0, time_limit * 0.25))
            best_plan, best_eval = randomized_case_search(data, env_dir, best_plan, best_eval, scratch_dir, phase_deadline)
        if time.time() < final_deadline:
            phase_deadline = min(final_deadline, time.time() + max(20.0, time_limit * 0.12))
            best_plan, best_eval = destroy_repair_case_search(data, env_dir, best_plan, best_eval, scratch_dir, phase_deadline)
        if time.time() < final_deadline:
            best_plan, best_eval = randomized_case_search(data, env_dir, best_plan, best_eval, scratch_dir, final_deadline)
        final_plan, final_eval = best_plan, best_eval
    summary = {
        "initial_scheduled_cases": count_scheduled(initial_plan),
        "final_scheduled_cases": count_scheduled(final_plan),
        "case_search_runtime_seconds": time.time() - start_time,
        "case_search_objective": final_eval.get("objective"),
    }
    return final_plan, final_eval, summary


def choose_station(data: dict[str, Any], tray_type: str) -> list[str]:
    tray = data["trays"][tray_type]
    skill = data["rules"][tray["specialty"]]["assembly_skill_group"]
    candidates = []
    for station_id, station in data["stations"].items():
        if station["skill_group"] != skill:
            continue
        if flag(station, "robot_cell") and not flag(tray, "robot_pack_eligible"):
            continue
        candidates.append(station_id)
    if not candidates and tray["specialty"] == "general":
        candidates = [sid for sid, station in data["stations"].items() if station["skill_group"] == "general"]
    return candidates


def batch_capacity_chunks(data: dict[str, Any], tray_type: str, quantity: int) -> list[int]:
    tray = data["trays"][tray_type]
    washer_cap = max(f(w, "capacity_kg") for w in data["washers"].values() if flag(w, "supports_heavy") or f(tray, "weight_kg") <= 12.0)
    sterilizer_cap = max(
        f(s, "capacity_kg") for s in data["sterilizers"].values() if s["cycle_type"] == tray["cycle_type"]
    )
    max_qty = max(1, int(min(washer_cap, sterilizer_cap) // f(tray, "weight_kg")))
    chunks = []
    remaining = quantity
    while remaining > 0:
        chunk = min(max_qty, remaining)
        chunks.append(chunk)
        remaining -= chunk
    return chunks


def schedule_one_batch(
    data: dict[str, Any],
    scenario_id: str,
    tray_type: str,
    quantity: int,
    source_case_id: str,
    dirty_time: float,
    counters: dict[str, int],
    next_washer: dict[str, float],
    next_station: dict[str, float],
    next_sterilizer: dict[str, float],
) -> dict[str, Any]:
    tray = data["trays"][tray_type]
    scenario = data["scenarios"][scenario_id]
    washer_candidates = [
        wid
        for wid, washer in data["washers"].items()
        if quantity * f(tray, "weight_kg") <= f(washer, "capacity_kg") + 1e-7
        and (flag(washer, "supports_heavy") or f(tray, "weight_kg") <= 12.0)
    ]
    sterilizer_candidates = [
        sid
        for sid, sterilizer in data["sterilizers"].items()
        if sterilizer["cycle_type"] == tray["cycle_type"]
        and quantity * f(tray, "weight_kg") <= f(sterilizer, "capacity_kg") + 1e-7
    ]
    station_candidates = choose_station(data, tray_type)
    best: tuple[float, dict[str, Any]] | None = None
    for washer_id in washer_candidates:
        washer = data["washers"][washer_id]
        wash_start = ceil5(max(dirty_time, f(washer, "open_min"), next_washer[washer_id]))
        wash_end = wash_start + math.ceil(f(washer, "cycle_minutes") * f(scenario, "wash_multiplier"))
        for station_id in station_candidates:
            station = data["stations"][station_id]
            assembly_start = ceil5(max(wash_end, f(station, "open_min"), next_station[station_id]))
            assembly_duration = math.ceil(
                f(tray, "assembly_minutes") * quantity * f(scenario, "assembly_multiplier") / max(1.0, f(station, "parallel_techs"))
            )
            assembly_end = assembly_start + assembly_duration
            for sterilizer_id in sterilizer_candidates:
                sterilizer = data["sterilizers"][sterilizer_id]
                sterilizer_start = ceil5(max(assembly_end, f(sterilizer, "open_min"), next_sterilizer[sterilizer_id]))
                sterilizer_end = sterilizer_start + math.ceil(f(sterilizer, "cycle_minutes") * f(scenario, "sterilizer_multiplier"))
                ready = sterilizer_end + f(tray, "dry_minutes") + f(tray, "inspection_minutes")
                if flag(tray, "implant_sensitive"):
                    ready += f(sterilizer, "implant_quarantine_min")
                candidate_row = {
                    "scenario_id": scenario_id,
                    "batch_id": "",
                    "tray_type": tray_type,
                    "quantity": quantity,
                    "source_case_id": source_case_id,
                    "washer_id": washer_id,
                    "wash_start": int(wash_start),
                    "assembly_station": station_id,
                    "assembly_start": int(assembly_start),
                    "sterilizer_id": sterilizer_id,
                    "sterilizer_start": int(sterilizer_start),
                    "ready_min": ready,
                }
                key = (ready, candidate_row)
                if best is None or key[0] < best[0]:
                    best = key
    if best is None:
        raise RuntimeError(f"no feasible equipment candidate for {tray_type}")
    row = best[1]
    counters[scenario_id] += 1
    row["batch_id"] = f"{scenario_id}_B{counters[scenario_id]:03d}"
    timing = batch_timing(data, scenario_id, row)
    next_washer[row["washer_id"]] = timing["wash_end"]
    next_station[row["assembly_station"]] = timing["assembly_end"]
    next_sterilizer[row["sterilizer_id"]] = timing["sterilizer_end"]
    row["ready_min"] = timing["ready_min"]
    return row


def build_scenario_rows(
    data: dict[str, Any],
    scenario_id: str,
    case_plan: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    scenario = data["scenarios"][scenario_id]
    scheduled = {
        case_id: {
            "case": data["cases"][case_id],
            "start": int(row["start_min"]),
            "end": int(row["start_min"]) + f(data["cases"][case_id], "duration_min"),
            "room_id": row["room_id"],
        }
        for case_id, row in case_plan.items()
        if row["scheduled"] == 1
    }
    case_order = sorted(scheduled, key=lambda cid: (scheduled[cid]["start"], data["cases"][cid]["priority"], cid))
    inventory = {
        tray_type: int(math.floor(f(tray, "initial_sterile_sets") * f(scenario, "initial_sterile_multiplier") + 1e-7))
        for tray_type, tray in data["trays"].items()
    }
    ready_events: list[tuple[float, str, int]] = []
    initial_dirty = {tray_type: int(data["trays"][tray_type]["initial_dirty_sets"]) for tray_type in data["trays"]}
    dirty_returns: dict[tuple[str, str], int] = defaultdict(int)
    next_washer = {wid: f(w, "open_min") for wid, w in data["washers"].items()}
    next_station = {sid: f(st, "open_min") for sid, st in data["stations"].items()}
    next_sterilizer = {sid: f(st, "open_min") for sid, st in data["sterilizers"].items()}
    batch_counters = defaultdict(int)
    tray_rows: list[dict[str, Any]] = []
    batch_rows: list[dict[str, Any]] = []
    cart_rows = build_cart_rows(data, scenario_id, scheduled)
    cart_departures = {row["case_id"]: row["start_min"] for row in cart_rows}
    loaner_used: dict[tuple[str, str], int] = defaultdict(int)
    emergency_used = 0

    def add_ready_until(minute: float) -> None:
        nonlocal ready_events
        ready_events.sort()
        remaining = []
        for ready_min, tray_type, quantity in ready_events:
            if ready_min <= minute + 1e-7:
                inventory[tray_type] += quantity
            else:
                remaining.append((ready_min, tray_type, quantity))
        ready_events = remaining

    def schedule_return(case_id: str, tray_type: str, quantity: int) -> None:
        if quantity <= 0:
            return
        dirty_returns[(case_id, tray_type)] += quantity
        dirty_time = scheduled[case_id]["end"]
        if dirty_time > 500:
            return
        for chunk in batch_capacity_chunks(data, tray_type, quantity):
            batch = schedule_one_batch(
                data,
                scenario_id,
                tray_type,
                chunk,
                case_id,
                dirty_time,
                batch_counters,
                next_washer,
                next_station,
                next_sterilizer,
            )
            batch_rows.append(batch)
            ready_events.append((batch["ready_min"], tray_type, chunk))

    # Process a portion of the initial dirty pool so mid-day cases can benefit.
    for tray_type, qty in sorted(initial_dirty.items(), key=lambda item: (-item[1], item[0])):
        if qty <= 0:
            continue
        pre_qty = min(qty, 1 if data["trays"][tray_type]["specialty"] in {"ortho", "cardiac", "neuro"} else 2)
        for chunk in batch_capacity_chunks(data, tray_type, pre_qty):
            batch = schedule_one_batch(
                data,
                scenario_id,
                tray_type,
                chunk,
                "INIT",
                0.0,
                batch_counters,
                next_washer,
                next_station,
                next_sterilizer,
            )
            batch_rows.append(batch)
            ready_events.append((batch["ready_min"], tray_type, chunk))

    for case_id in case_order:
        info = scheduled[case_id]
        cart_depart = cart_departures[case_id]
        add_ready_until(cart_depart)
        reqs = [(tray_type, qty) for (cid, tray_type), qty in data["requirements"].items() if cid == case_id]
        reqs.sort(key=lambda item: (-f(data["trays"][item[0]], "collision_risk"), item[0]))
        regular_to_return: dict[str, int] = defaultdict(int)
        for tray_type, required in reqs:
            remaining = required
            regular = min(remaining, inventory.get(tray_type, 0))
            if regular:
                source = "initial" if data["trays"][tray_type]["initial_sterile_sets"] > 0 else "reprocessed"
                tray_rows.append(make_tray_row(scenario_id, case_id, tray_type, regular, source))
                inventory[tray_type] -= regular
                regular_to_return[tray_type] += regular
                remaining -= regular
            if remaining > 0:
                vendor_choice = choose_vendor(data, scenario_id, tray_type, cart_depart, remaining, loaner_used, info["case"])
                if vendor_choice is not None:
                    vendor_id, qty = vendor_choice
                    tray_rows.append(make_tray_row(scenario_id, case_id, tray_type, qty, "loaner", vendor_id))
                    loaner_used[(vendor_id, tray_type)] += qty
                    remaining -= qty
            if remaining > 0 and can_use_emergency(data, scenario_id, tray_type, info["case"], emergency_used, remaining):
                tray_rows.append(make_tray_row(scenario_id, case_id, tray_type, remaining, "emergency"))
                regular_to_return[tray_type] += remaining
                emergency_used += remaining
                remaining = 0
            if remaining > 0:
                # Last-resort loaner, even if expensive; the evaluator will reject truly impossible choices.
                vendor_choice = choose_vendor(data, scenario_id, tray_type, cart_depart, remaining, loaner_used, info["case"], relaxed=True)
                if vendor_choice is not None:
                    vendor_id, qty = vendor_choice
                    tray_rows.append(make_tray_row(scenario_id, case_id, tray_type, qty, "loaner", vendor_id))
                    loaner_used[(vendor_id, tray_type)] += qty
                    remaining -= qty
            if remaining > 0:
                tray_rows.append(make_tray_row(scenario_id, case_id, tray_type, remaining, "emergency"))
                regular_to_return[tray_type] += remaining
                emergency_used += remaining
        for tray_type, quantity in regular_to_return.items():
            schedule_return(case_id, tray_type, quantity)

    return tray_rows, batch_rows, cart_rows


def build_cart_rows(data: dict[str, Any], scenario_id: str, scheduled: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    routes_by_room = {route["room_id"]: route for route in data["routes"].values()}
    windows_by_elevator: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for window in data["cart_windows"]:
        if window["scenario_id"] == scenario_id:
            windows_by_elevator[window["elevator_id"]].append(window)
    for windows in windows_by_elevator.values():
        windows.sort(key=lambda row: (f(row, "window_start_min"), f(row, "window_end_min")))
    assignments = assign_cart_windows_for_schedule(data, scenario_id, scheduled, routes_by_room, windows_by_elevator)
    rows: list[dict[str, Any]] = []
    ordered_cases = sorted(scheduled.items(), key=lambda item: (item[1]["start"], item[0]))
    for case_id, info in ordered_cases:
        route = routes_by_room[info["room_id"]]
        required_trays = sum(qty for (req_case, _tray), qty in data["requirements"].items() if req_case == case_id)
        latest = math.floor(
            min(
                info["start"] - f(route, "min_room_setup_buffer_min"),
                info["start"] - f(route, "travel_minutes") - f(route, "cart_load_minutes") - f(route, "room_settle_minutes"),
            )
        )
        earliest = math.ceil(max(0.0, info["start"] - f(route, "max_staging_lead_min")))
        chosen_depart = assignments.get(case_id)
        if chosen_depart is None:
            chosen_depart = int(latest)
        rows.append(
            {
                "row_type": "cart",
                "scenario_id": scenario_id,
                "case_id": case_id,
                "room_id": info["room_id"],
                "start_min": chosen_depart,
                "scheduled": "",
                "tray_type": "",
                "quantity": required_trays,
                "source": route["route_id"],
                "source_case_id": "",
                "batch_id": f"{scenario_id}_K{len(rows) + 1:03d}",
                "washer_id": "",
                "wash_start": "",
                "assembly_station": "",
                "assembly_start": "",
                "sterilizer_id": "",
                "sterilizer_start": "",
                "loaner_vendor": "",
                "emergency_flag": "",
                "notes": "",
            }
        )
    return rows


def assign_cart_windows_for_schedule(
    data: dict[str, Any],
    scenario_id: str,
    scheduled: dict[str, dict[str, Any]],
    routes_by_room: dict[str, dict[str, Any]],
    windows_by_elevator: dict[str, list[dict[str, Any]]],
) -> dict[str, int]:
    candidates_by_elevator: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for case_id, info in scheduled.items():
        route = routes_by_room[info["room_id"]]
        required_trays = sum(qty for (req_case, _tray), qty in data["requirements"].items() if req_case == case_id)
        latest = math.floor(
            min(
                info["start"] - f(route, "min_room_setup_buffer_min"),
                info["start"] - f(route, "travel_minutes") - f(route, "cart_load_minutes") - f(route, "room_settle_minutes"),
            )
        )
        earliest = math.ceil(max(0.0, info["start"] - f(route, "max_staging_lead_min")))
        options = []
        for window in windows_by_elevator[route["elevator_id"]]:
            start = math.ceil(max(earliest, f(window, "window_start_min")))
            end = math.floor(min(latest, f(window, "window_end_min") - 1))
            if start > end:
                continue
            options.append({"window": window, "depart": int(end)})
        options.sort(key=lambda row: (-row["depart"], f(row["window"], "window_end_min"), row["window"]["window_id"]))
        candidates_by_elevator[route["elevator_id"]].append(
            {
                "case_id": case_id,
                "tray_sets": required_trays,
                "target": info["start"],
                "options": options,
            }
        )

    assignments: dict[str, int] = {}
    for elevator_id, carts in candidates_by_elevator.items():
        usage: dict[str, dict[str, int]] = defaultdict(lambda: {"trips": 0, "tray_sets": 0})
        chosen: dict[str, int] = {}
        carts.sort(key=lambda cart: (len(cart["options"]), -cart["tray_sets"], cart["target"], cart["case_id"]))

        def search(index: int) -> bool:
            if index == len(carts):
                return True
            cart = carts[index]
            for option in cart["options"]:
                window = option["window"]
                window_id = window["window_id"]
                next_trips = usage[window_id]["trips"] + 1
                next_sets = usage[window_id]["tray_sets"] + cart["tray_sets"]
                if next_trips > int(window["max_cart_trips"]):
                    continue
                if next_sets > int(window["max_tray_sets"]):
                    continue
                usage[window_id]["trips"] = next_trips
                usage[window_id]["tray_sets"] = next_sets
                chosen[cart["case_id"]] = option["depart"]
                if search(index + 1):
                    return True
                chosen.pop(cart["case_id"], None)
                usage[window_id]["trips"] -= 1
                usage[window_id]["tray_sets"] -= cart["tray_sets"]
            return False

        if search(0):
            assignments.update(chosen)
    return assignments


def choose_vendor(
    data: dict[str, Any],
    scenario_id: str,
    tray_type: str,
    case_start: float,
    needed: int,
    loaner_used: dict[tuple[str, str], int],
    case: dict[str, Any],
    relaxed: bool = False,
) -> tuple[str, int] | None:
    tray = data["trays"][tray_type]
    if not flag(tray, "loaner_allowed"):
        return None
    scenario = data["scenarios"][scenario_id]
    candidates = []
    for (vendor_id, vendor_tray), vendor in data["vendors"].items():
        if vendor_tray != tray_type:
            continue
        arrival = f(vendor, "arrival_min") + f(scenario, "loaner_delay_min")
        if not relaxed and arrival > case_start + 1e-7:
            continue
        if flag(tray, "implant_sensitive") and flag(case, "implant_case") and not flag(vendor, "credentialed_implant"):
            continue
        spare = int(vendor["max_sets"]) - loaner_used[(vendor_id, tray_type)]
        if spare <= 0:
            continue
        candidates.append((arrival, f(vendor, "cost_per_set"), vendor_id, min(needed, spare)))
    if not candidates:
        return None
    candidates.sort()
    return candidates[0][2], candidates[0][3]


def can_use_emergency(data: dict[str, Any], scenario_id: str, tray_type: str, case: dict[str, Any], used: int, needed: int) -> bool:
    tray = data["trays"][tray_type]
    scenario = data["scenarios"][scenario_id]
    if not flag(tray, "emergency_allowed"):
        return False
    if used + needed > int(scenario["max_emergency_cycles"]):
        return False
    rule = data["rules"][case["specialty"]]
    if int(rule["max_emergency_cases"]) <= 0:
        return False
    return True


def make_tray_row(
    scenario_id: str,
    case_id: str,
    tray_type: str,
    quantity: int,
    source: str,
    vendor_id: str = "",
) -> dict[str, Any]:
    return {
        "row_type": "tray",
        "scenario_id": scenario_id,
        "case_id": case_id,
        "room_id": "",
        "start_min": "",
        "scheduled": "",
        "tray_type": tray_type,
        "quantity": int(quantity),
        "source": source,
        "source_case_id": "",
        "batch_id": "",
        "washer_id": "",
        "wash_start": "",
        "assembly_station": "",
        "assembly_start": "",
        "sterilizer_id": "",
        "sterilizer_start": "",
        "loaner_vendor": vendor_id if source == "loaner" else "",
        "emergency_flag": 1 if source == "emergency" else "",
        "notes": "",
    }


def solution_rows(data: dict[str, Any], case_plan: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for case_id in sorted(data["cases"]):
        plan = case_plan[case_id]
        rows.append(
            {
                "row_type": "case",
                "scenario_id": "",
                "case_id": case_id,
                "room_id": plan["room_id"],
                "start_min": plan["start_min"],
                "scheduled": plan["scheduled"],
                "tray_type": "",
                "quantity": "",
                "source": "",
                "source_case_id": "",
                "batch_id": "",
                "washer_id": "",
                "wash_start": "",
                "assembly_station": "",
                "assembly_start": "",
                "sterilizer_id": "",
                "sterilizer_start": "",
                "loaner_vendor": "",
                "emergency_flag": "",
                "notes": "",
            }
        )
    for scenario_id in sorted(data["scenarios"]):
        tray_rows, batch_rows, cart_rows = build_scenario_rows(data, scenario_id, case_plan)
        rows.extend(cart_rows)
        rows.extend(tray_rows)
        for batch in batch_rows:
            rows.append(
                {
                    "row_type": "batch",
                    "scenario_id": batch["scenario_id"],
                    "case_id": "",
                    "room_id": "",
                    "start_min": "",
                    "scheduled": "",
                    "tray_type": batch["tray_type"],
                    "quantity": int(batch["quantity"]),
                    "source": "reprocess",
                    "source_case_id": batch["source_case_id"],
                    "batch_id": batch["batch_id"],
                    "washer_id": batch["washer_id"],
                    "wash_start": int(batch["wash_start"]),
                    "assembly_station": batch["assembly_station"],
                    "assembly_start": int(batch["assembly_start"]),
                    "sterilizer_id": batch["sterilizer_id"],
                    "sterilizer_start": int(batch["sterilizer_start"]),
                    "loaner_vendor": "",
                    "emergency_flag": "",
                    "notes": "",
                }
            )
    return rows


def write_solution(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({column: row.get(column, "") for column in REQUIRED_COLUMNS})


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/sterile_processing_robust_schedule_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    start = time.time()
    data = load_data(args.env_dir)
    case_plan, search_eval, search_summary = build_improved_case_schedule(data, args.env_dir, args.time_limit)
    rows = solution_rows(data, case_plan)
    write_solution(args.output, rows)
    evaluation = evaluate(args.output, args.env_dir)
    payload = {
        "status": "heuristic_complete" if evaluation.get("feasible") else "heuristic_infeasible",
        "objective": evaluation.get("objective"),
        "best_bound": None,
        "initial_scheduled_cases": search_summary["initial_scheduled_cases"],
        "scheduled_cases": sum(1 for row in case_plan.values() if row["scheduled"] == 1),
        "rows_written": len(rows),
        "case_search_runtime_seconds": search_summary["case_search_runtime_seconds"],
        "case_search_objective": search_eval.get("objective"),
        "runtime_seconds": time.time() - start,
        "solution_path": str(args.output),
        "evaluation_error_count": evaluation.get("error_count"),
    }
    print(json.dumps(payload, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

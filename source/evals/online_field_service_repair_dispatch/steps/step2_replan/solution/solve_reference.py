#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import random
from collections import defaultdict
from copy import deepcopy
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    OUTPUT_FILE,
    PARTS,
    REQUIRED_COLUMNS,
    STAGE_CLOCK,
    STAGE_WAVE,
    available_parts,
    allowed_by_access_window,
    frozen,
    load_data,
    num,
    parse_solution,
    previous_decisions,
    service_minutes,
    skill_level,
    truthy,
    validate_and_score,
)


def build_assignment_model(
    data: dict,
    stage: str,
    visible: dict[str, dict],
    previous: dict[str, dict],
    parts_left: dict[tuple[str, str], float],
) -> tuple[Model, dict[str, object], dict[tuple[str, str, str], object]]:
    wave = STAGE_WAVE[stage]
    technicians = data["technicians_by_id"]
    current_time = STAGE_CLOCK[stage]["current_time"] if stage != "initial" else 0
    pending = [tid for tid in visible if tid not in previous or previous[tid].get("decision") != "defer"]

    model = Model(f"field_service_assignment_{stage}")
    model.setParam("limits/time", 1.0)
    model.setParam("display/verblevel", 0)

    schedule = {tid: model.addVar(vtype="B", name=f"schedule[{tid}]") for tid in pending}
    assign: dict[tuple[str, str, str], object] = {}
    for tid in pending:
        ticket = visible[tid]
        for primary_id, primary in technicians.items():
            if not compatible_primary(ticket, primary):
                continue
            if truthy(ticket["two_technician_required"]):
                assistants = [
                    assistant_id
                    for assistant_id, assistant in technicians.items()
                    if compatible_assistant(ticket, assistant, primary)
                ]
            else:
                assistants = [""]
            for assistant_id in assistants:
                assign[tid, primary_id, assistant_id] = model.addVar(
                    vtype="B",
                    name=f"assign[{tid},{primary_id},{assistant_id or 'solo'}]",
                )

    for tid in pending:
        choices = [var for key, var in assign.items() if key[0] == tid]
        if choices:
            model.addCons(schedule[tid] == quicksum(choices), name=f"choose_one[{tid}]")
        else:
            model.addCons(schedule[tid] == 0, name=f"no_crew[{tid}]")

    for tid in pending:
        ticket = visible[tid]
        pred = ticket.get("predecessor_ticket_id", "").strip()
        if pred and pred in schedule:
            model.addCons(schedule[tid] <= schedule[pred], name=f"precedence[{tid}]")
        if previous.get(tid, {}).get("decision") == "schedule" and frozen(previous[tid], stage):
            model.addCons(schedule[tid] == 1, name=f"frozen_keep[{tid}]")
        if num(ticket, "deadline_minute") < current_time + service_minutes(ticket, next(iter(technicians.values()))):
            model.addCons(schedule[tid] == 0, name=f"past_deadline[{tid}]")

    for tech_id, tech in technicians.items():
        available_minutes = max(0.0, num(tech, "shift_end") + num(tech, "overtime_limit") - max(num(tech, "shift_start"), current_time))
        workload = []
        for (tid, primary_id, assistant_id), var in assign.items():
            if tech_id not in {primary_id, assistant_id}:
                continue
            ticket = visible[tid]
            home = tech["home_node"]
            travel_proxy = data["travel_by_key"].get((home, ticket["node_id"]), 0.0) + data["travel_by_key"].get((ticket["node_id"], home), 0.0)
            workload.append((service_minutes(ticket, technicians[primary_id]) + travel_proxy) * var)
        if workload:
            model.addCons(quicksum(workload) <= available_minutes, name=f"tech_proxy_capacity[{tech_id}]")

    for primary_id in technicians:
        for part in PARTS:
            demand = [
                num(visible[tid], part) * var
                for (tid, p_id, _assistant_id), var in assign.items()
                if p_id == primary_id
            ]
            if demand:
                model.addCons(
                    quicksum(demand) <= max(0.0, parts_left.get((primary_id, part), 0.0)),
                    name=f"part_capacity[{primary_id},{part}]",
                )

    priority_weight = {"P1": 6000.0, "P2": 2200.0, "P3": 800.0}
    objective_terms = []
    for tid in pending:
        ticket = visible[tid]
        objective_terms.append((priority_weight.get(ticket["priority"], 500.0) + num(ticket, "deferral_penalty")) * schedule[tid])
    for (tid, primary_id, assistant_id), var in assign.items():
        ticket = visible[tid]
        primary = technicians[primary_id]
        home = primary["home_node"]
        travel_proxy = data["travel_by_key"].get((home, ticket["node_id"]), 0.0) + data["travel_by_key"].get((ticket["node_id"], home), 0.0)
        skill_bonus = 40.0 * skill_level(primary, ticket["required_skill"])
        if assistant_id:
            skill_bonus += 25.0 * skill_level(technicians[assistant_id], ticket.get("secondary_skill") or ticket["required_skill"])
        objective_terms.append((skill_bonus - 0.9 * travel_proxy - 0.05 * service_minutes(ticket, primary)) * var)
    model.setObjective(quicksum(objective_terms), "maximize")
    return model, schedule, assign


def infer_stage(env_dir: Path) -> str:
    marker_path = env_dir / "data" / "current_wave.json"
    if marker_path.exists():
        try:
            wave = int(json.loads(marker_path.read_text()).get("current_wave", 1))
            return {1: "initial", 2: "wave2", 3: "wave3"}.get(wave, "initial")
        except Exception:
            return "initial"
    return "initial"


def build_model(env_dir: Path = DEFAULT_ENV_DIR, stage: str | None = None) -> tuple[Model, dict[str, object], dict[tuple[str, str, str], object]]:
    stage = stage or infer_stage(env_dir)
    data = load_data(env_dir)
    visible = {tid: row for tid, row in data["tickets_by_id"].items() if int(num(row, "reveal_wave")) <= STAGE_WAVE[stage]}
    previous, _ = previous_decisions(env_dir, stage)
    parts_left = available_parts(data, STAGE_WAVE[stage])
    return build_assignment_model(data, stage, visible, previous, parts_left)


def model_guided_order(
    data: dict,
    stage: str,
    visible: dict[str, dict],
    previous: dict[str, dict],
    parts_left: dict[tuple[str, str], float],
) -> list[str]:
    pending = [tid for tid in visible if tid not in previous]
    if not pending:
        return []
    cache = data.setdefault("_model_guided_order_cache", {})
    if stage in cache:
        return list(cache[stage])
    try:
        model, schedule, _assign = build_assignment_model(data, stage, visible, previous, parts_left)
        model.optimize()
        chosen = {tid for tid, var in schedule.items() if model.getVal(var) > 0.5}
    except Exception:
        chosen = set()

    priority_rank = {"P1": 0, "P2": 1, "P3": 2}
    ordered = sorted(
        pending,
        key=lambda tid: (
            0 if tid in chosen else 1,
            priority_rank.get(visible[tid]["priority"], 9),
            num(visible[tid], "due_minute"),
            -num(visible[tid], "deferral_penalty"),
            tid,
        ),
    )
    cache[stage] = ordered
    return list(ordered)


def compatible_primary(ticket: dict, tech: dict) -> bool:
    return skill_level(tech, ticket["required_skill"]) > 0 and (not truthy(ticket["bucket_required"]) or truthy(tech["bucket_truck"]))


def compatible_assistant(ticket: dict, tech: dict, primary: dict) -> bool:
    if tech["technician_id"] == primary["technician_id"]:
        return False
    required = ticket["secondary_skill"] or ticket["required_skill"]
    if skill_level(tech, required) <= 0:
        return False
    if truthy(ticket["bucket_required"]) and not (truthy(tech["bucket_truck"]) or truthy(primary["bucket_truck"])):
        return False
    if ticket["risk_class"] == "high" and max(num(tech, "seniority"), num(primary, "seniority")) < 3:
        return False
    return True


def row_for(ticket_id: str, dec: dict) -> dict:
    if dec["decision"] == "defer":
        return {"ticket_id": ticket_id, "decision": "defer", "primary_technician": "", "assistant_technician": "", "start_minute": ""}
    return {
        "ticket_id": ticket_id,
        "decision": "schedule",
        "primary_technician": dec["primary"],
        "assistant_technician": dec.get("assistant", ""),
        "start_minute": int(dec["start"]),
    }


def write_solution(path: Path, decisions: dict[str, dict], tickets: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for tid in sorted(tickets):
            writer.writerow(row_for(tid, decisions.get(tid, {"decision": "defer"})))


def build_candidate(data: dict, stage: str, order_mode: str, seed: int, env_dir: Path, tmp_path: Path) -> tuple[dict, dict]:
    rng = random.Random(seed)
    wave = STAGE_WAVE[stage]
    visible = {tid: row for tid, row in data["tickets_by_id"].items() if int(num(row, "reveal_wave")) <= wave}
    previous, _ = previous_decisions(env_dir, stage)
    technicians = data["technicians_by_id"]
    parts_left = available_parts(data, wave)
    routes: dict[str, list[dict]] = {tid: [] for tid in technicians}
    decisions: dict[str, dict] = {}

    def add_event(ticket_id: str, primary_id: str, assistant_id: str, start: int) -> None:
        ticket = visible[ticket_id]
        primary = technicians[primary_id]
        duration = service_minutes(ticket, primary)
        event = {"ticket_id": ticket_id, "node": ticket["node_id"], "start": start, "finish": start + duration, "duration": duration}
        routes[primary_id].append(event)
        routes[primary_id].sort(key=lambda e: (e["start"], e["ticket_id"]))
        if assistant_id:
            routes[assistant_id].append(dict(event))
            routes[assistant_id].sort(key=lambda e: (e["start"], e["ticket_id"]))
        for part in PARTS:
            parts_left[(primary_id, part)] = parts_left.get((primary_id, part), 0.0) - num(ticket, part)
        decisions[ticket_id] = {"decision": "schedule", "primary": primary_id, "assistant": assistant_id, "start": start}

    for tid, prev in previous.items():
        if tid in visible and prev.get("decision") == "schedule":
            add_event(tid, prev["primary"], prev.get("assistant", ""), int(prev["start"]))
        elif tid in visible and prev.get("decision") == "defer":
            decisions[tid] = {"decision": "defer"}

    def route_tail(tech_id: str) -> tuple[str, float]:
        route = sorted(routes[tech_id], key=lambda e: (e["start"], e["ticket_id"]))
        if not route:
            tech = technicians[tech_id]
            return tech["home_node"], num(tech, "shift_start")
        last = route[-1]
        return last["node"], last["finish"]

    def staging_ok(ticket_id: str, start: int, finish: int) -> bool:
        ticket = visible[ticket_id]
        region = ticket["region"]
        for limit in data["staging_limits"]:
            if limit["region"] != region:
                continue
            start_limit = num(limit, "start_minute")
            end_limit = num(limit, "end_minute")
            if start >= end_limit or finish <= start_limit:
                continue
            checkpoints = {max(start, start_limit), min(finish, end_limit)}
            active_intervals = [(ticket_id, start, finish)]
            for other_id, dec in decisions.items():
                if dec.get("decision") != "schedule" or other_id not in visible:
                    continue
                other = visible[other_id]
                if other["region"] != region:
                    continue
                primary = technicians[dec["primary"]]
                other_start = int(dec["start"])
                other_finish = other_start + service_minutes(other, primary)
                if other_start < end_limit and other_finish > start_limit:
                    active_intervals.append((other_id, other_start, other_finish))
                    checkpoints.add(max(other_start, start_limit))
                    checkpoints.add(min(other_finish, end_limit))
            for point in sorted(checkpoints):
                if not (start_limit <= point < end_limit):
                    continue
                active = sum(1 for _tid, s, e in active_intervals if s <= point < e)
                if active > num(limit, "max_active_crews") + 1e-7:
                    return False
        return True

    def earliest_for(ticket: dict, primary_id: str, assistant_id: str) -> tuple[int, float] | None:
        primary = technicians[primary_id]
        if not compatible_primary(ticket, primary):
            return None
        crew = [primary_id]
        if truthy(ticket["two_technician_required"]):
            if not assistant_id:
                return None
            assistant = technicians[assistant_id]
            if not compatible_assistant(ticket, assistant, primary):
                return None
            crew.append(assistant_id)
        elif assistant_id:
            return None
        duration = service_minutes(ticket, primary)
        start = max(num(ticket, "release_minute"), STAGE_CLOCK[stage]["current_time"] if stage != "initial" else 0)
        windows = data["access_by_ticket"].get(ticket["ticket_id"], [])
        if windows:
            start = max(start, min(num(row, "earliest_start_minute") for row in windows))
        added_travel = 0.0
        for tech_id in crew:
            last_node, tail = route_tail(tech_id)
            travel = data["travel_by_key"].get((last_node, ticket["node_id"]))
            if travel is None:
                return None
            start = max(start, tail + travel)
            added_travel += travel
        start = int(math.ceil(start))
        if windows:
            feasible_starts = []
            for row in windows:
                lo = int(math.ceil(num(row, "earliest_start_minute")))
                hi = int(math.floor(num(row, "latest_start_minute")))
                if start <= hi:
                    feasible_starts.append(max(start, lo))
            if not feasible_starts:
                return None
            start = min(feasible_starts)
        if not allowed_by_access_window(data, ticket["ticket_id"], start):
            return None
        finish = start + duration
        if finish > num(ticket, "deadline_minute"):
            return None
        for tech_id in crew:
            back = data["travel_by_key"].get((ticket["node_id"], technicians[tech_id]["home_node"]), 0.0)
            route_end = finish + back
            if route_end > num(technicians[tech_id], "shift_end") + num(technicians[tech_id], "overtime_limit"):
                return None
        for part in PARTS:
            if parts_left.get((primary_id, part), 0.0) < num(ticket, part) - 1e-7:
                return None
        if order_mode.startswith("model") and not staging_ok(ticket["ticket_id"], start, finish):
            return None
        late = max(0, finish - num(ticket, "due_minute"))
        score = 0.64 * added_travel + num(primary, "wage_per_min") * duration + late * num(ticket, "late_penalty_per_min")
        return start, score

    pending = [tid for tid in visible if tid not in decisions]
    priority_rank = {"P1": 0, "P2": 1, "P3": 2}
    if order_mode == "model":
        pending = [tid for tid in model_guided_order(data, stage, visible, previous, parts_left) if tid in pending]
    elif order_mode == "model_lns":
        guided = [tid for tid in model_guided_order(data, stage, visible, previous, parts_left) if tid in pending]
        rank = {tid: idx for idx, tid in enumerate(guided)}
        pending.sort(
            key=lambda tid: (
                0 if visible[tid]["priority"] == "P1" else 1,
                rank.get(tid, len(rank)) + rng.random() * max(1, len(pending)) * 0.85,
                num(visible[tid], "due_minute"),
                tid,
            )
        )
    elif order_mode == "due":
        pending.sort(key=lambda tid: (0 if visible[tid]["priority"] == "P1" else 1 if previous.get(tid, {}).get("decision") == "schedule" else 2 + priority_rank[visible[tid]["priority"]], num(visible[tid], "due_minute"), -num(visible[tid], "deferral_penalty")))
    elif order_mode == "density":
        pending.sort(key=lambda tid: (0 if visible[tid]["priority"] == "P1" else 1 if previous.get(tid, {}).get("decision") == "schedule" else 2 + priority_rank[visible[tid]["priority"]], -(num(visible[tid], "deferral_penalty") / max(num(visible[tid], "base_service_minutes"), 1)), num(visible[tid], "due_minute")))
    elif order_mode == "region":
        pending.sort(key=lambda tid: (0 if visible[tid]["priority"] == "P1" else 1 if previous.get(tid, {}).get("decision") == "schedule" else 2 + priority_rank[visible[tid]["priority"]], visible[tid]["region"], num(visible[tid], "due_minute")))
    else:
        rng.shuffle(pending)
        pending.sort(key=lambda tid: (0 if visible[tid]["priority"] == "P1" else 1 if previous.get(tid, {}).get("decision") == "schedule" else 2 + priority_rank[visible[tid]["priority"]], rng.random()))

    for tid in pending:
        ticket = visible[tid]
        pred = ticket.get("predecessor_ticket_id", "").strip()
        if pred and pred in visible and decisions.get(pred, {}).get("decision") != "schedule":
            decisions[tid] = {"decision": "defer"}
            continue
        best = None
        for primary_id, primary in technicians.items():
            if truthy(ticket["two_technician_required"]):
                assistants = [aid for aid in technicians if aid != primary_id]
            else:
                assistants = [""]
            for assistant_id in assistants:
                got = earliest_for(ticket, primary_id, assistant_id)
                if got is None:
                    continue
                start, score = got
                if pred and pred in decisions and decisions[pred].get("decision") == "schedule":
                    pred_ticket = visible[pred]
                    pred_primary = technicians[decisions[pred]["primary"]]
                    pred_finish = decisions[pred]["start"] + service_minutes(pred_ticket, pred_primary)
                    if start < pred_finish + 15:
                        continue
                change = 0.0
                prev = previous.get(tid)
                if prev and prev.get("decision") == "schedule" and not frozen(prev, stage):
                    if primary_id != prev.get("primary") or assistant_id != prev.get("assistant", "") or abs(start - int(prev.get("start", start))) > 20:
                        change = num(ticket, "change_penalty")
                rank_bonus = -0.35 * num(ticket, "deferral_penalty")
                candidate = (score + change + rank_bonus, start, primary_id, assistant_id)
                if best is None or candidate < best:
                    best = candidate
        if best is None:
            decisions[tid] = {"decision": "defer"}
        else:
            _, start, primary_id, assistant_id = best
            add_event(tid, primary_id, assistant_id, start)

    write_solution(tmp_path, decisions, visible)
    evaluation = validate_and_score(tmp_path, env_dir, stage, write_state=False)
    return decisions, evaluation


def solve(env_dir: Path, stage: str, output: Path, time_limit: float, quiet: bool) -> dict:
    data = load_data(env_dir)
    visible = {tid: row for tid, row in data["tickets_by_id"].items() if int(num(row, "reveal_wave")) <= STAGE_WAVE[stage]}
    modes = ["due", "density", "region"] + [f"random{i}" for i in range(21)] + ["model"] + [f"model_lns{i}" for i in range(12)]
    best_decisions = None
    best_eval = None
    candidates = 0
    tmp = output.with_suffix(".candidate.csv")
    for i, mode in enumerate(modes):
        if mode.startswith("model_lns"):
            order_mode = "model_lns"
        elif mode.startswith("random"):
            order_mode = "random"
        else:
            order_mode = mode
        decisions, evaluation = build_candidate(data, stage, order_mode, 1009 + 37 * i, env_dir, tmp)
        candidates += 1
        if evaluation.get("feasible"):
            if best_eval is None or evaluation["objective"] < best_eval["objective"]:
                best_eval = evaluation
                best_decisions = decisions
    if best_decisions is None:
        # Write the least-bad candidate for diagnostics, then fail loudly.
        decisions, evaluation = build_candidate(data, stage, "due", 17, env_dir, tmp)
        write_solution(output, decisions, visible)
        raise RuntimeError(f"No feasible candidate found for {stage}: {evaluation.get('errors')[:5]}")
    write_solution(output, best_decisions, visible)
    final_eval = validate_and_score(output, env_dir, stage, write_state=True)
    return {
        "stage": stage,
        "status": "heuristic_feasible",
        "objective": final_eval["objective"],
        "reference_objective": final_eval["objective"],
        "best_bound": None,
        "objective_sense": "minimize",
        "bound_sense": "lower",
        "time_limit_seconds": time_limit,
        "candidate_count": candidates,
        "visible_ticket_count": final_eval["visible_ticket_count"],
        "scheduled_count": final_eval["scheduled_count"],
        "deferred_count": final_eval["deferred_count"],
        "evaluation": final_eval,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--metadata-output", type=Path)
    args = parser.parse_args()
    output = args.output or (args.env_dir / "submissions" / OUTPUT_FILE[args.stage])
    payload = solve(args.env_dir, args.stage, output, args.time_limit, args.quiet)
    if args.metadata_output:
        args.metadata_output.parent.mkdir(parents=True, exist_ok=True)
        args.metadata_output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in payload.items() if k != "evaluation"}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

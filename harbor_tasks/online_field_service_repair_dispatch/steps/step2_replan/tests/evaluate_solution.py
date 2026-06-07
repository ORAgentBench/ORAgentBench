#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_field_service_repair_dispatch"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["ticket_id", "decision", "primary_technician", "assistant_technician", "start_minute"]
STAGE_WAVE = {"initial": 1, "wave2": 2, "wave3": 3}
PREVIOUS_FILE = {"wave2": "initial_plan.csv", "wave3": "step2_replan.csv"}
OUTPUT_FILE = {"initial": "initial_plan.csv", "wave2": "step2_replan.csv", "wave3": "step3_replan.csv"}
STAGE_CLOCK = {
    "initial": {"current_time": 0, "freeze_until": 0},
    "wave2": {"current_time": 210, "freeze_until": 330},
    "wave3": {"current_time": 430, "freeze_until": 520},
}
PARTS = ["part_ont", "part_radio", "part_battery", "part_router"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "1.0", "true", "yes"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    rows = {
        "technicians": read_csv(data_dir / "technicians.csv"),
        "tickets": read_csv(data_dir / "tickets.csv"),
        "travel": read_csv(data_dir / "travel_times.csv"),
        "replenishments": read_csv(data_dir / "spare_replenishments.csv"),
        "policies": read_csv(data_dir / "region_policies.csv"),
        "access_windows": read_csv(data_dir / "access_windows.csv") if (data_dir / "access_windows.csv").exists() else [],
        "staging_limits": read_csv(data_dir / "crew_staging_limits.csv") if (data_dir / "crew_staging_limits.csv").exists() else [],
    }
    marker = json.loads((data_dir / "current_wave.json").read_text()) if (data_dir / "current_wave.json").exists() else {"current_wave": 1}
    return {
        **rows,
        "current": marker,
        "technicians_by_id": {r["technician_id"]: r for r in rows["technicians"]},
        "tickets_by_id": {r["ticket_id"]: r for r in rows["tickets"]},
        "travel_by_key": {(r["from_node"], r["to_node"]): num(r, "travel_minutes") for r in rows["travel"]},
        "policy_by_region": {r["region"]: r for r in rows["policies"]},
        "access_by_ticket": group_access_windows(rows["access_windows"]),
    }


def group_access_windows(rows: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        grouped[row["ticket_id"]].append(row)
    return grouped


def allowed_by_access_window(data: dict, ticket_id: str, start: float) -> bool:
    windows = data["access_by_ticket"].get(ticket_id, [])
    if not windows:
        return True
    return any(num(row, "earliest_start_minute") <= start <= num(row, "latest_start_minute") for row in windows)


def skill_level(tech: dict, skill: str) -> int:
    if not skill:
        return 99
    for token in tech["skills"].split("|"):
        name, _, level = token.partition(":")
        if name == skill:
            try:
                return int(level)
            except ValueError:
                return 0
    return 0


def service_minutes(ticket: dict, primary: dict) -> int:
    level = max(skill_level(primary, ticket["required_skill"]), 1)
    multiplier = {1: 1.28, 2: 1.0, 3: 0.83}.get(level, 1.15)
    return int(math.ceil(num(ticket, "base_service_minutes") * multiplier))


def parse_solution(path: Path) -> tuple[dict[str, dict], list[str]]:
    decisions: dict[str, dict] = {}
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return decisions, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            tid = row["ticket_id"].strip()
            decision = row["decision"].strip().lower()
            primary = row["primary_technician"].strip()
            assistant = row["assistant_technician"].strip()
            raw_start = row["start_minute"].strip()
            if not tid:
                errors.append(f"Line {line_no}: empty ticket_id")
                continue
            if tid in decisions:
                errors.append(f"Line {line_no}: duplicate ticket_id {tid}")
                continue
            if decision not in {"schedule", "defer"}:
                errors.append(f"Line {line_no}: decision for {tid} must be schedule or defer")
                continue
            start = None
            if decision == "defer":
                if primary or assistant or raw_start:
                    errors.append(f"Line {line_no}: deferred ticket {tid} must leave technician and start fields blank")
            else:
                if not primary or not raw_start:
                    errors.append(f"Line {line_no}: scheduled ticket {tid} must include primary_technician and start_minute")
                try:
                    start = int(round(float(raw_start)))
                except ValueError:
                    errors.append(f"Line {line_no}: start_minute for {tid} must be numeric")
            decisions[tid] = {"decision": decision, "primary": primary, "assistant": assistant, "start": start}
    return decisions, errors


def previous_decisions(env_dir: Path, stage: str) -> tuple[dict[str, dict], list[str]]:
    if stage == "initial":
        return {}, []
    path = env_dir / "submissions" / PREVIOUS_FILE[stage]
    if not path.exists():
        return {}, [f"Missing previous plan {path}"]
    return parse_solution(path)


def available_parts(data: dict, wave: int) -> dict[tuple[str, str], float]:
    avail = {}
    for tech in data["technicians"]:
        for part in PARTS:
            avail[(tech["technician_id"], part)] = num(tech, part)
    for row in data["replenishments"]:
        if int(num(row, "wave")) <= wave:
            for part in PARTS:
                avail[(row["technician_id"], part)] = avail.get((row["technician_id"], part), 0.0) + num(row, part)
    return avail


def frozen(previous: dict | None, stage: str) -> bool:
    return bool(previous and previous.get("decision") == "schedule" and previous.get("start") is not None and previous["start"] <= STAGE_CLOCK[stage]["freeze_until"])


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    wave = STAGE_WAVE[stage]
    visible = {tid: row for tid, row in data["tickets_by_id"].items() if int(num(row, "reveal_wave")) <= wave}
    decisions, errors = parse_solution(solution_path)
    previous, prev_errors = previous_decisions(env_dir, stage)
    errors.extend(prev_errors)

    missing = sorted(set(visible) - set(decisions))
    extra = sorted(set(decisions) - set(visible))
    if missing:
        errors.append(f"Missing rows for visible tickets: {', '.join(missing[:10])}{'...' if len(missing) > 10 else ''}")
    if extra:
        errors.append(f"Rows submitted for tickets not visible in this wave: {', '.join(extra[:10])}{'...' if len(extra) > 10 else ''}")

    tech_events: dict[str, list[dict]] = defaultdict(list)
    part_use: dict[tuple[str, str], float] = defaultdict(float)
    scheduled: dict[str, dict] = {}
    deferred_count = 0
    travel_cost = 0.0
    service_cost = 0.0
    overtime_cost = 0.0
    lateness_cost = 0.0
    deferral_cost = 0.0
    change_cost = 0.0

    for tid, dec in decisions.items():
        if tid not in visible:
            continue
        ticket = visible[tid]
        prev = previous.get(tid)
        if frozen(prev, stage):
            for key, label in [("decision", "decision"), ("primary", "primary_technician"), ("assistant", "assistant_technician"), ("start", "start_minute")]:
                if dec.get(key) != prev.get(key):
                    errors.append(f"Ticket {tid} is frozen from the previous plan and cannot change {label}")
        if prev and prev.get("decision") == "schedule" and dec["decision"] == "defer":
            errors.append(f"Ticket {tid} was already promised and cannot be deferred in a later wave")
        if ticket["priority"] == "P1" and dec["decision"] != "schedule":
            errors.append(f"P1 ticket {tid} must be scheduled")
        if dec["decision"] == "defer":
            deferred_count += 1
            deferral_cost += num(ticket, "deferral_penalty")
            continue
        primary_id = dec["primary"]
        assistant_id = dec["assistant"]
        start = dec["start"]
        if start is None:
            continue
        if start < num(ticket, "release_minute") - 1e-7:
            errors.append(f"Ticket {tid} starts before release minute")
        if stage != "initial" and not frozen(prev, stage) and start < STAGE_CLOCK[stage]["current_time"]:
            errors.append(f"Ticket {tid} is newly planned before the current replanning time")
        if not allowed_by_access_window(data, tid, start):
            windows = data["access_by_ticket"].get(tid, [])
            labels = ", ".join(f"{int(num(w, 'earliest_start_minute'))}-{int(num(w, 'latest_start_minute'))}" for w in windows)
            errors.append(f"Ticket {tid} starts outside released access window(s): start {start}, allowed {labels}")
        if primary_id not in data["technicians_by_id"]:
            errors.append(f"Ticket {tid}: unknown primary technician {primary_id}")
            continue
        primary = data["technicians_by_id"][primary_id]
        if skill_level(primary, ticket["required_skill"]) <= 0:
            errors.append(f"Ticket {tid}: primary technician {primary_id} lacks {ticket['required_skill']}")
        if truthy(ticket["bucket_required"]) and not truthy(primary["bucket_truck"]):
            errors.append(f"Ticket {tid}: primary technician {primary_id} lacks bucket truck")
        if truthy(ticket["two_technician_required"]):
            if not assistant_id:
                errors.append(f"Ticket {tid}: assistant_technician is required")
                continue
            if assistant_id == primary_id:
                errors.append(f"Ticket {tid}: primary and assistant technicians must be distinct")
                continue
            if assistant_id not in data["technicians_by_id"]:
                errors.append(f"Ticket {tid}: unknown assistant technician {assistant_id}")
                continue
            assistant = data["technicians_by_id"][assistant_id]
            required_assist = ticket["secondary_skill"] or ticket["required_skill"]
            if skill_level(assistant, required_assist) <= 0:
                errors.append(f"Ticket {tid}: assistant technician {assistant_id} lacks {required_assist}")
            if truthy(ticket["bucket_required"]) and not (truthy(primary["bucket_truck"]) or truthy(assistant["bucket_truck"])):
                errors.append(f"Ticket {tid}: a bucket truck is required on the crew")
            if ticket["risk_class"] == "high" and max(num(primary, "seniority"), num(assistant, "seniority")) < 3:
                errors.append(f"Ticket {tid}: high-risk two-technician work needs at least one senior technician")
            crew = [primary_id, assistant_id]
        else:
            if assistant_id:
                errors.append(f"Ticket {tid}: assistant_technician must be blank for one-person work")
            crew = [primary_id]
        duration = service_minutes(ticket, primary)
        finish = start + duration
        if finish > num(ticket, "deadline_minute") + 1e-7:
            errors.append(f"Ticket {tid} misses hard deadline: finish {finish}, deadline {num(ticket, 'deadline_minute'):.0f}")
        late = max(0.0, finish - num(ticket, "due_minute"))
        lateness_cost += late * num(ticket, "late_penalty_per_min")
        for part in PARTS:
            part_use[(primary_id, part)] += num(ticket, part)
        for tech_id in crew:
            tech_events[tech_id].append({"ticket_id": tid, "node": ticket["node_id"], "start": start, "finish": finish, "duration": duration})
        if prev and prev.get("decision") == "schedule" and not frozen(prev, stage):
            if dec.get("primary") != prev.get("primary") or dec.get("assistant") != prev.get("assistant") or abs((dec.get("start") or 0) - (prev.get("start") or 0)) > 20:
                change_cost += num(ticket, "change_penalty")
        scheduled[tid] = {"start": start, "finish": finish, "primary": primary_id, "assistant": assistant_id, "node": ticket["node_id"]}

    for tid, row in visible.items():
        predecessor = row.get("predecessor_ticket_id", "").strip()
        if predecessor and tid in scheduled:
            if predecessor not in scheduled:
                errors.append(f"Ticket {tid} depends on predecessor {predecessor}, which is not scheduled")
            elif scheduled[tid]["start"] < scheduled[predecessor]["finish"] + 15:
                errors.append(f"Ticket {tid} starts before predecessor {predecessor} is repaired and verified")

    for region, policy in data["policy_by_region"].items():
        critical = [tid for tid, row in visible.items() if row["region"] == region and row["priority"] in {"P1", "P2"}]
        if critical:
            required = math.ceil(num(policy, "min_p1_p2_service_rate") * len(critical) - 1e-9)
            served = sum(1 for tid in critical if tid in scheduled)
            if served < required:
                errors.append(f"Region {region} P1/P2 service floor not met: scheduled {served}, required {required}")

    staging_usage = {}
    for limit in data["staging_limits"]:
        region = limit["region"]
        start_limit = num(limit, "start_minute")
        end_limit = num(limit, "end_minute")
        max_active = num(limit, "max_active_crews")
        overlapping = [
            (tid, plan)
            for tid, plan in scheduled.items()
            if visible[tid]["region"] == region and plan["start"] < end_limit and plan["finish"] > start_limit
        ]
        checkpoints = sorted({start_limit, end_limit, *(plan["start"] for _, plan in overlapping), *(plan["finish"] for _, plan in overlapping)})
        peak = 0
        for point in checkpoints:
            if not (start_limit <= point < end_limit):
                continue
            active = sum(1 for _, plan in overlapping if plan["start"] <= point < plan["finish"])
            peak = max(peak, active)
        staging_usage[limit["interval_id"]] = {
            "region": region,
            "start_minute": start_limit,
            "end_minute": end_limit,
            "max_active_crews": max_active,
            "peak_active_crews": peak,
            "tickets": [tid for tid, _ in overlapping],
        }
        if peak > max_active + 1e-7:
            errors.append(f"Staging limit exceeded for {limit['interval_id']} in {region}: peak active crews {peak}, limit {max_active:.0f}")

    avail = available_parts(data, wave)
    for (tech_id, part), used in sorted(part_use.items()):
        limit = avail.get((tech_id, part), 0.0)
        if used > limit + 1e-7:
            errors.append(f"Van stock exceeded for {tech_id}/{part}: used {used:.1f}, available {limit:.1f}")

    route_details = {}
    for tech_id, events in sorted(tech_events.items()):
        tech = data["technicians_by_id"][tech_id]
        last_node = tech["home_node"]
        last_finish = num(tech, "shift_start")
        route_travel = 0.0
        for event in sorted(events, key=lambda e: (e["start"], e["ticket_id"])):
            travel = data["travel_by_key"].get((last_node, event["node"]))
            if travel is None:
                errors.append(f"Missing travel time from {last_node} to {event['node']} for {tech_id}")
                travel = 10**6
            route_travel += travel
            if event["start"] < last_finish + travel - 1e-7:
                errors.append(f"Technician {tech_id} route overlap before {event['ticket_id']}: start {event['start']}, earliest {last_finish + travel:.1f}")
            last_node = event["node"]
            last_finish = event["finish"]
        back = data["travel_by_key"].get((last_node, tech["home_node"]), 0.0)
        route_travel += back
        route_end = last_finish + back
        regular_end = num(tech, "shift_end")
        overtime = max(0.0, route_end - regular_end)
        if overtime > num(tech, "overtime_limit") + 1e-7:
            errors.append(f"Technician {tech_id} overtime exceeds limit: {overtime:.1f} > {num(tech, 'overtime_limit'):.1f}")
        travel_cost += 0.64 * route_travel
        service_cost += num(tech, "wage_per_min") * sum(e["duration"] for e in events)
        overtime_cost += num(tech, "overtime_cost_per_min") * overtime
        route_details[tech_id] = {"jobs": [e["ticket_id"] for e in sorted(events, key=lambda e: (e["start"], e["ticket_id"]))], "travel_minutes": route_travel, "route_end": route_end, "overtime": overtime}

    objective = travel_cost + service_cost + overtime_cost + lateness_cost + deferral_cost + change_cost
    feasible = not errors
    if write_state and feasible:
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"wave{wave}_field_service_state.json").write_text(json.dumps({"stage": stage, "current_wave": wave, "scheduled": scheduled, "objective": objective}, indent=2, sort_keys=True) + "\n")
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "objective_sense": "minimize",
        "visible_ticket_count": len(visible),
        "scheduled_count": len(scheduled),
        "deferred_count": deferred_count,
        "two_technician_ticket_count": sum(1 for t in visible.values() if truthy(t["two_technician_required"])),
        "components": {
            "travel_cost": travel_cost,
            "service_cost": service_cost,
            "overtime_cost": overtime_cost,
            "lateness_cost": lateness_cost,
            "deferral_cost": deferral_cost,
            "change_cost": change_cost,
        },
        "route_details": route_details,
        "part_use": {"|".join(k): v for k, v in sorted(part_use.items())},
        "staging_usage": staging_usage,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    payload = validate_and_score(args.solution, args.env_dir, args.stage, write_state=not args.no_write_state)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["feasible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

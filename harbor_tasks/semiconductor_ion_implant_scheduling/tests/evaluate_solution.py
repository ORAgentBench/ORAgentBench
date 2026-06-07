#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "semiconductor_ion_implant_scheduling"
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


def num(value: Any, default: float | None = None) -> float:
    if value in (None, ""):
        if default is None:
            raise ValueError("missing numeric value")
        return default
    return float(value)


def as_int(value: Any) -> int:
    return int(float(value))


def overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return a_start < b_end - EPS and b_start < a_end - EPS


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    lots = {row["lot_id"]: row for row in read_csv(data_dir / "lots.csv")}
    operations = {row["operation_id"]: row for row in read_csv(data_dir / "operations.csv")}
    machines = {row["machine_id"]: row for row in read_csv(data_dir / "machines.csv")}
    qualifications: dict[tuple[str, str], float] = {}
    for row in read_csv(data_dir / "machine_qualifications.csv"):
        qualifications[row["machine_id"], row["recipe_id"]] = num(row["process_multiplier"])
    setup_times = {
        (row["station_type"], row["from_setup_family"], row["to_setup_family"]): num(row["setup_minutes"])
        for row in read_csv(data_dir / "setup_times.csv")
    }
    maintenance = read_csv(data_dir / "maintenance_windows.csv")
    operator_calendar = read_csv(data_dir / "operator_calendar.csv")
    reticle_calendar = read_csv(data_dir / "reticle_calendar.csv")
    family_buffer = {
        row["product_family"]: row["buffer_zone"]
        for row in read_csv(data_dir / "family_buffer_zones.csv")
    }
    buffer_capacity = read_csv(data_dir / "buffer_capacity.csv")
    expiry = {
        (row["operation_id"], row["machine_id"]): num(row["latest_start_min"])
        for row in read_csv(data_dir / "operation_machine_expiry.csv")
    }
    commitments = read_csv(data_dir / "family_commitments.csv")
    ops_by_lot: dict[str, list[dict[str, str]]] = defaultdict(list)
    for operation in operations.values():
        ops_by_lot[operation["lot_id"]].append(operation)
    for rows in ops_by_lot.values():
        rows.sort(key=lambda row: as_int(row["op_index"]))
    return {
        "config": config,
        "lots": lots,
        "operations": operations,
        "machines": machines,
        "qualifications": qualifications,
        "setup_times": setup_times,
        "maintenance": maintenance,
        "operator_calendar": operator_calendar,
        "reticle_calendar": reticle_calendar,
        "family_buffer": family_buffer,
        "buffer_capacity": buffer_capacity,
        "expiry": expiry,
        "commitments": commitments,
        "ops_by_lot": ops_by_lot,
    }


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict) or not isinstance(payload.get("events"), list):
        return [], ["Solution JSON must contain an events list"]
    events: list[dict[str, Any]] = []
    event_ids: set[str] = set()
    for idx, raw in enumerate(payload["events"]):
        if not isinstance(raw, dict):
            errors.append(f"events[{idx}] must be an object")
            continue
        event_id = str(raw.get("event_id", "")).strip()
        if not event_id:
            errors.append(f"events[{idx}] is missing event_id")
            continue
        if event_id in event_ids:
            errors.append(f"Duplicate event_id {event_id}")
            continue
        event_ids.add(event_id)
        event_type = str(raw.get("event_type", "")).strip().lower()
        if event_type not in {"process", "clean"}:
            errors.append(f"{event_id}: event_type must be process or clean")
            continue
        machine_id = str(raw.get("machine_id", "")).strip()
        if machine_id not in data["machines"]:
            errors.append(f"{event_id}: unknown machine_id {machine_id}")
            continue
        try:
            start = float(raw.get("start_min"))
            end = float(raw.get("end_min"))
        except Exception:
            errors.append(f"{event_id}: start_min and end_min must be numeric")
            continue
        if not (math.isfinite(start) and math.isfinite(end)) or end <= start + EPS:
            errors.append(f"{event_id}: invalid event time interval")
            continue
        if start < -EPS or end > float(data["config"]["horizon_minutes"]) + EPS:
            errors.append(f"{event_id}: event lies outside the planning horizon")
        item = {
            "event_id": event_id,
            "event_type": event_type,
            "machine_id": machine_id,
            "start": start,
            "end": end,
            "batch_id": str(raw.get("batch_id", "")).strip(),
        }
        if event_type == "process":
            operation_id = str(raw.get("operation_id", "")).strip()
            if operation_id not in data["operations"]:
                errors.append(f"{event_id}: unknown operation_id {operation_id}")
                continue
            item["operation_id"] = operation_id
        else:
            item["clean_type"] = str(raw.get("clean_type", "standard_clean")).strip()
        events.append(item)
    return events, errors


def setup_minutes(data: dict[str, Any], previous_family: str, next_family: str, station_type: str) -> float:
    if not previous_family or not next_family:
        return 0.0
    return data["setup_times"].get((station_type, previous_family, next_family), 0.0)


def event_duration_required(data: dict[str, Any], operation: dict[str, str], machine_id: str) -> float:
    multiplier = data["qualifications"][machine_id, operation["recipe_id"]]
    return num(operation["base_process_min"]) * multiplier


def check_operator_capacity(
    data: dict[str, Any],
    intervals_by_skill: dict[str, list[tuple[float, float, str]]],
    errors: list[str],
) -> None:
    calendars: dict[str, list[tuple[float, float, int]]] = defaultdict(list)
    for row in data["operator_calendar"]:
        calendars[row["skill"]].append((num(row["start_min"]), num(row["end_min"]), as_int(row["capacity"])))
    for skill, intervals in intervals_by_skill.items():
        if not intervals:
            continue
        points = set()
        for start, end, _ in intervals:
            points.add(start)
            points.add(end)
        for start, end, _ in calendars.get(skill, []):
            points.add(start)
            points.add(end)
        ordered = sorted(points)
        for a, b in zip(ordered, ordered[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = [label for start, end, label in intervals if start < mid < end or abs(start - mid) <= EPS]
            if not active:
                continue
            capacity = 0
            for start, end, cap in calendars.get(skill, []):
                if start <= mid + EPS and mid <= end + EPS:
                    capacity = cap
                    break
            if capacity <= 0:
                errors.append(f"Operator skill {skill}: no coverage for interval {a:.1f}-{b:.1f}")
            elif len(active) > capacity:
                sample = ", ".join(active[:5])
                errors.append(
                    f"Operator skill {skill}: capacity {capacity} exceeded during {a:.1f}-{b:.1f} "
                    f"by {len(active)} events ({sample})"
                )


def check_calendar_capacity(
    label: str,
    capacity_rows: list[dict[str, str]],
    key_field: str,
    cap_field: str,
    intervals_by_key: dict[str, list[tuple[float, float, str]]],
    errors: list[str],
) -> dict[str, int]:
    max_active_by_key: dict[str, int] = {}
    calendars: dict[str, list[tuple[float, float, int]]] = defaultdict(list)
    for row in capacity_rows:
        calendars[row[key_field]].append((num(row["start_min"]), num(row["end_min"]), as_int(row[cap_field])))
    for key, intervals in intervals_by_key.items():
        if not intervals:
            continue
        points = set()
        for start, end, _ in intervals:
            points.add(start)
            points.add(end)
        for start, end, _ in calendars.get(key, []):
            points.add(start)
            points.add(end)
        max_active = 0
        for a, b in zip(sorted(points), sorted(points)[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = [item for start, end, item in intervals if start < mid < end]
            if not active:
                continue
            max_active = max(max_active, len(active))
            capacity = 0
            for start, end, cap in calendars.get(key, []):
                if start <= mid + EPS and mid <= end + EPS:
                    capacity = cap
                    break
            if capacity <= 0:
                errors.append(f"{label} {key}: no capacity calendar covers {a:.1f}-{b:.1f}")
            elif len(active) > capacity:
                sample = ", ".join(active[:6])
                errors.append(
                    f"{label} {key}: capacity {capacity} exceeded during {a:.1f}-{b:.1f} "
                    f"by {len(active)} lots ({sample})"
                )
        max_active_by_key[key] = max_active
    return max_active_by_key


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    events, errors = parse_solution(solution_path, data)
    process_events = [event for event in events if event["event_type"] == "process"]
    clean_events = [event for event in events if event["event_type"] == "clean"]

    by_operation: dict[str, dict[str, Any]] = {}
    for event in process_events:
        op_id = event["operation_id"]
        if op_id in by_operation:
            errors.append(f"Operation {op_id} is scheduled more than once")
        by_operation[op_id] = event
    missing = sorted(set(data["operations"]) - set(by_operation))
    if missing:
        errors.append(f"Missing scheduled operations: {', '.join(missing[:20])}" + (" ..." if len(missing) > 20 else ""))

    machine_process_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    group_map: dict[tuple[str, float, float, str], list[dict[str, Any]]] = defaultdict(list)
    completion_by_lot: dict[str, float] = {}
    buffer_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    intervals_by_skill: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    reticle_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)

    for event in process_events:
        op = data["operations"][event["operation_id"]]
        machine = data["machines"][event["machine_id"]]
        if machine["station_type"] != op["station_type"]:
            errors.append(f"{event['event_id']}: machine station type does not match operation station type")
        if (event["machine_id"], op["recipe_id"]) not in data["qualifications"]:
            errors.append(f"{event['event_id']}: machine is not qualified for recipe {op['recipe_id']}")
            continue
        if event["start"] < num(machine["available_from"]) - EPS or event["end"] > num(machine["available_to"]) + EPS:
            errors.append(f"{event['event_id']}: machine availability window is violated")
        latest = data["expiry"].get((event["operation_id"], event["machine_id"]))
        if latest is not None and event["start"] > latest + EPS:
            errors.append(f"{event['event_id']}: operation starts after its machine-specific latest start")
        operator_end = min(event["end"], event["start"] + num(op["operator_minutes"]))
        intervals_by_skill[op["operator_skill"]].append((event["start"], operator_end, event["event_id"]))
        if op["reticle_id"]:
            reticle_intervals[op["reticle_id"]].append((event["start"], event["end"], event["event_id"]))
        batch_id = event["batch_id"] or event["operation_id"]
        group_map[event["machine_id"], round(event["start"], 6), round(event["end"], 6), batch_id].append(event)

    for clean in clean_events:
        machine = data["machines"][clean["machine_id"]]
        required = num(machine["clean_minutes"], 0.0)
        if required <= 0:
            errors.append(f"{clean['event_id']}: clean event is not valid on a machine without chamber-clean requirements")
        if clean["end"] - clean["start"] + EPS < required:
            errors.append(f"{clean['event_id']}: clean duration is shorter than machine requirement")
        intervals_by_skill["maintenance_tech"].append((clean["start"], clean["end"], clean["event_id"]))

    setup_cost_minutes = 0.0
    batch_start_count = 0
    for (machine_id, start, end, batch_id), grouped_events in group_map.items():
        operations = [data["operations"][event["operation_id"]] for event in grouped_events]
        machine = data["machines"][machine_id]
        if len(grouped_events) > 1:
            if any(as_int(op["can_batch"]) != 1 for op in operations):
                errors.append(f"Batch {batch_id} on {machine_id}: contains a non-batchable operation")
            recipes = {op["recipe_id"] for op in operations}
            groups = {op["batch_group"] for op in operations}
            if len(recipes) != 1 or len(groups) != 1:
                errors.append(f"Batch {batch_id} on {machine_id}: mixed recipe or batch group")
            wafers = sum(num(data["lots"][op["lot_id"]]["wafer_count"]) for op in operations)
            max_wafers = min(num(op["max_batch_wafers"], wafers) for op in operations)
            if wafers > max_wafers + EPS:
                errors.append(f"Batch {batch_id} on {machine_id}: wafer load {wafers:.1f} exceeds batch capacity {max_wafers:.1f}")
        required_duration = max(event_duration_required(data, op, machine_id) for op in operations)
        if end - start + EPS < required_duration:
            errors.append(f"Batch/event {batch_id} on {machine_id}: duration is shorter than required processing time")
        family = operations[0]["setup_family"]
        machine_process_groups[machine_id].append(
            {
                "start": start,
                "end": end,
                "family": family,
                "station_type": machine["station_type"],
                "event_ids": [event["event_id"] for event in grouped_events],
                "operations": operations,
                "risk_load": sum(
                    num(data["lots"][op["lot_id"]]["wafer_count"]) * num(op["risk_load_factor"], 0.0)
                    for op in operations
                ),
            }
        )
        if machine["station_type"] == "furnace":
            batch_start_count += 1

    for machine_id, groups in machine_process_groups.items():
        groups.sort(key=lambda item: (item["start"], item["end"]))
        for prev, cur in zip(groups, groups[1:]):
            gap = setup_minutes(data, prev["family"], cur["family"], cur["station_type"])
            setup_cost_minutes += gap
            if cur["start"] + EPS < prev["end"] + gap:
                errors.append(
                    f"Machine {machine_id}: insufficient setup gap between {prev['event_ids'][0]} "
                    f"and {cur['event_ids'][0]} (needs {gap:.1f} min)"
                )

    for machine_id, machine in data["machines"].items():
        intervals: list[tuple[float, float, str, str, float]] = []
        for group in machine_process_groups.get(machine_id, []):
            intervals.append((group["start"], group["end"], "process", group["event_ids"][0], group["risk_load"]))
        for clean in clean_events:
            if clean["machine_id"] == machine_id:
                intervals.append((clean["start"], clean["end"], "clean", clean["event_id"], 0.0))
        for row in data["maintenance"]:
            if row["machine_id"] == machine_id:
                intervals.append((num(row["start_min"]), num(row["end_min"]), "maintenance", row["reason"], 0.0))
        intervals.sort(key=lambda item: (item[0], item[1]))
        for prev, cur in zip(intervals, intervals[1:]):
            if overlaps(prev[0], prev[1], cur[0], cur[1]):
                errors.append(f"Machine {machine_id}: {prev[3]} overlaps {cur[3]}")
        threshold = num(machine["clean_threshold_load"], 0.0)
        if threshold > 0:
            load = 0.0
            for start, end, kind, label, risk_load in intervals:
                if kind in {"clean", "maintenance"}:
                    load = 0.0
                    continue
                load += risk_load
                if load > threshold + EPS:
                    errors.append(f"Machine {machine_id}: chamber load exceeds clean threshold before {label}")

    for lot_id, rows in data["ops_by_lot"].items():
        lot = data["lots"][lot_id]
        previous_end: float | None = None
        for op in rows:
            event = by_operation.get(op["operation_id"])
            if event is None:
                continue
            if previous_end is None:
                if event["start"] < num(lot["release_min"]) - EPS:
                    errors.append(f"{op['operation_id']}: starts before lot release")
            else:
                min_wait = num(op["min_wait_after_prev"], 0.0)
                max_wait_raw = op["max_wait_after_prev"]
                if event["start"] < previous_end + min_wait - EPS:
                    errors.append(f"{op['operation_id']}: violates minimum queue time after previous operation")
                if max_wait_raw not in ("", None):
                    max_wait = num(max_wait_raw)
                    if event["start"] > previous_end + max_wait + EPS:
                        errors.append(f"{op['operation_id']}: exceeds maximum queue/hold time after previous operation")
            previous_end = event["end"]
        if previous_end is not None:
            completion_by_lot[lot_id] = previous_end

        for prev_op, next_op in zip(rows, rows[1:]):
            if prev_op["station_type"] != "implant" or next_op["station_type"] != "furnace":
                continue
            prev_event = by_operation.get(prev_op["operation_id"])
            next_event = by_operation.get(next_op["operation_id"])
            if prev_event is None or next_event is None:
                continue
            if next_event["start"] > prev_event["end"] + EPS:
                zone = data["family_buffer"].get(lot["product_family"])
                if zone is None:
                    errors.append(f"Lot {lot_id}: no FOUP buffer zone listed for product family {lot['product_family']}")
                else:
                    buffer_intervals[zone].append((prev_event["end"], next_event["start"], lot_id))

    for reticle_id, intervals in reticle_intervals.items():
        intervals.sort()
        for prev, cur in zip(intervals, intervals[1:]):
            if overlaps(prev[0], prev[1], cur[0], cur[1]):
                errors.append(f"Reticle {reticle_id}: {prev[2]} overlaps {cur[2]}")
        for row in data["reticle_calendar"]:
            if row["reticle_id"] != reticle_id or row["status"] != "unavailable":
                continue
            for start, end, label in intervals:
                if overlaps(start, end, num(row["start_min"]), num(row["end_min"])):
                    errors.append(f"Reticle {reticle_id}: {label} overlaps an unavailable inspection window")

    check_operator_capacity(data, intervals_by_skill, errors)
    max_buffer_active = check_calendar_capacity(
        "FOUP buffer",
        data["buffer_capacity"],
        "buffer_zone",
        "capacity_lots",
        buffer_intervals,
        errors,
    )

    tardiness_cost = 0.0
    flow_cost = 0.0
    hot_late_lots: list[str] = []
    for lot_id, completion in completion_by_lot.items():
        lot = data["lots"][lot_id]
        priority = num(lot["priority_weight"])
        late = max(0.0, completion - num(lot["due_min"]))
        multiplier = num(config["hot_lot_late_multiplier"]) if as_int(lot["hot_lot"]) else 1.0
        if late > EPS and as_int(lot["hot_lot"]):
            hot_late_lots.append(lot_id)
        tardiness_cost += late * priority * num(config["tardiness_cost_per_priority_minute"]) * multiplier
        flow_cost += (completion - num(lot["release_min"])) * priority * num(config["flow_time_cost_per_priority_minute"])

    commitment_penalty = 0.0
    missed_commitments: list[str] = []
    for row in data["commitments"]:
        family = row["product_family"]
        commit_min = num(row["commit_min"])
        required = as_int(row["minimum_completed_lots"])
        completed = sum(
            1
            for lot_id, completion in completion_by_lot.items()
            if data["lots"][lot_id]["product_family"] == family and completion <= commit_min + EPS
        )
        if completed < required:
            missing_count = required - completed
            commitment_penalty += missing_count * num(row["penalty_per_missing_lot"])
            missed_commitments.append(f"{family}:{completed}/{required}")

    clean_cost = len(clean_events) * num(config["clean_event_cost"])
    setup_cost = setup_cost_minutes * num(config["setup_cost_per_minute"])
    batch_cost = batch_start_count * num(config["batch_start_cost"])
    total_cost = tardiness_cost + flow_cost + setup_cost + clean_cost + batch_cost + commitment_penalty

    return {
        "feasible": len(errors) == 0,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": total_cost,
        "total_cost": total_cost,
        "components": {
            "tardiness_cost": tardiness_cost,
            "flow_time_cost": flow_cost,
            "setup_cost": setup_cost,
            "clean_cost": clean_cost,
            "batch_start_cost": batch_cost,
            "commitment_penalty": commitment_penalty,
        },
        "diagnostics": {
            "scheduled_operations": len(by_operation),
            "process_events": len(process_events),
            "clean_events": len(clean_events),
            "machine_count": len(data["machines"]),
            "lot_count": len(data["lots"]),
            "hot_late_lots": hot_late_lots,
            "missed_commitments": missed_commitments,
            "max_buffer_active_lots": max_buffer_active,
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a semiconductor ion-implant scheduling solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

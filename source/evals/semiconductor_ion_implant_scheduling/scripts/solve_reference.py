#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import os
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    EPS,
    evaluate,
    event_duration_required,
    load_data,
    num,
    overlaps,
    setup_minutes,
)


def machine_qualified_for(data: dict[str, Any], operation: dict[str, str]) -> list[str]:
    machines = []
    for machine_id, machine in data["machines"].items():
        if machine["station_type"] != operation["station_type"]:
            continue
        if (machine_id, operation["recipe_id"]) in data["qualifications"]:
            machines.append(machine_id)
    return sorted(machines)


def operator_capacity_ok(
    data: dict[str, Any],
    operator_intervals: dict[str, list[tuple[float, float]]],
    skill: str,
    start: float,
    end: float,
) -> tuple[bool, float]:
    for row in data["operator_calendar"]:
        if row["skill"] != skill:
            continue
        cal_start, cal_end = num(row["start_min"]), num(row["end_min"])
        if start >= cal_start - EPS and end <= cal_end + EPS:
            capacity = int(float(row["capacity"]))
            active = [(a, b) for a, b in operator_intervals[skill] if overlaps(a, b, start, end)]
            if len(active) < capacity:
                return True, start
            next_start = min(b for a, b in active if overlaps(a, b, start, end))
            return False, max(next_start, start + 1.0)
    future_windows = [
        num(row["start_min"])
        for row in data["operator_calendar"]
        if row["skill"] == skill and num(row["start_min"]) >= start - EPS
    ]
    return False, (min(future_windows) if future_windows else start + 30.0)


def reticle_ok(
    data: dict[str, Any],
    reticle_intervals: dict[str, list[tuple[float, float]]],
    reticle_id: str,
    start: float,
    end: float,
) -> tuple[bool, float]:
    if not reticle_id:
        return True, start
    for row in data["reticle_calendar"]:
        if row["reticle_id"] == reticle_id and row["status"] == "unavailable":
            if overlaps(start, end, num(row["start_min"]), num(row["end_min"])):
                return False, num(row["end_min"])
    for a, b in reticle_intervals[reticle_id]:
        if overlaps(a, b, start, end):
            return False, b
    return True, start


def fixed_maintenance(data: dict[str, Any], machine_id: str) -> list[tuple[float, float]]:
    return sorted(
        (num(row["start_min"]), num(row["end_min"]))
        for row in data["maintenance"]
        if row["machine_id"] == machine_id
    )


def avoid_maintenance(data: dict[str, Any], machine_id: str, start: float, end: float) -> tuple[bool, float]:
    for a, b in fixed_maintenance(data, machine_id):
        if overlaps(a, b, start, end):
            return False, b
    return True, start


def find_process_start(
    data: dict[str, Any],
    state: dict[str, Any],
    operation: dict[str, str],
    machine_id: str,
    ready_time: float,
) -> tuple[float, float] | None:
    machine = data["machines"][machine_id]
    duration = event_duration_required(data, operation, machine_id) + 0.08
    start = max(ready_time, num(machine["available_from"]), state["machine_end"][machine_id])
    last_family = state["last_family"].get(machine_id)
    last_process_end = state["last_process_end"].get(machine_id)
    if last_family and last_process_end is not None:
        start = max(
            start,
            last_process_end
            + setup_minutes(data, last_family, operation["setup_family"], operation["station_type"])
            + 0.08,
        )
    latest = data["expiry"].get((operation["operation_id"], machine_id), float("inf"))
    for _ in range(500):
        end = start + duration
        if end > num(machine["available_to"]) + EPS:
            return None
        if start > latest + EPS:
            return None
        ok, shifted = avoid_maintenance(data, machine_id, start, end)
        if not ok:
            start = shifted
            continue
        ok, shifted = reticle_ok(data, state["reticle_intervals"], operation["reticle_id"], start, end)
        if not ok:
            start = shifted
            continue
        operator_end = min(end, start + num(operation["operator_minutes"]))
        ok, shifted = operator_capacity_ok(
            data,
            state["operator_intervals"],
            operation["operator_skill"],
            start,
            operator_end,
        )
        if not ok:
            start = shifted
            continue
        return start, end
    return None


def schedule_clean(data: dict[str, Any], state: dict[str, Any], machine_id: str, events: list[dict[str, Any]]) -> bool:
    machine = data["machines"][machine_id]
    duration = num(machine["clean_minutes"], 0.0)
    if duration <= 0:
        return True
    start = max(state["machine_end"][machine_id], num(machine["available_from"]))
    for _ in range(300):
        end = start + duration
        ok, shifted = avoid_maintenance(data, machine_id, start, end)
        if not ok:
            start = shifted
            continue
        ok, shifted = operator_capacity_ok(data, state["operator_intervals"], "maintenance_tech", start, end)
        if not ok:
            start = shifted
            continue
        event_id = f"C{len([e for e in events if e['event_type'] == 'clean']) + 1:04d}"
        events.append(
            {
                "event_id": event_id,
                "event_type": "clean",
                "machine_id": machine_id,
                "start_min": round(start, 3),
                "end_min": round(end, 3),
                "clean_type": "implant_chamber",
            }
        )
        state["machine_end"][machine_id] = end
        state["machine_load"][machine_id] = 0.0
        state["operator_intervals"]["maintenance_tech"].append((start, end))
        return True
    return False


def schedule_operation(
    data: dict[str, Any],
    state: dict[str, Any],
    operation: dict[str, str],
    ready_time: float,
    events: list[dict[str, Any]],
) -> tuple[float, str]:
    candidates: list[tuple[float, float, str]] = []
    for machine_id in machine_qualified_for(data, operation):
        result = find_process_start(data, state, operation, machine_id, ready_time)
        if result is None:
            continue
        start, end = result
        setup_bias = 0.0
        last_family = state["last_family"].get(machine_id)
        if last_family:
            setup_bias = setup_minutes(data, last_family, operation["setup_family"], operation["station_type"])
        candidates.append((end + float(state.get("setup_bias_weight", 0.12)) * setup_bias, start, machine_id))
    if not candidates:
        raise RuntimeError(f"No feasible machine slot found for {operation['operation_id']}")
    _, start, machine_id = min(candidates)
    machine = data["machines"][machine_id]
    risk_load = num(data["lots"][operation["lot_id"]]["wafer_count"]) * num(operation["risk_load_factor"], 0.0)
    threshold = num(machine["clean_threshold_load"], 0.0)
    if threshold > 0 and state["machine_load"][machine_id] + risk_load > threshold + EPS:
        if not schedule_clean(data, state, machine_id, events):
            raise RuntimeError(f"Could not place a clean before {operation['operation_id']} on {machine_id}")
        result = find_process_start(data, state, operation, machine_id, ready_time)
        if result is None:
            # A clean may make a different machine better or necessary.
            return schedule_operation(data, state, operation, ready_time, events)
        start, end = result
    else:
        result = find_process_start(data, state, operation, machine_id, ready_time)
        if result is None:
            return schedule_operation(data, state, operation, ready_time, events)
        start, end = result
    event_id = f"E{len([e for e in events if e['event_type'] == 'process']) + 1:04d}"
    batch_id = operation["operation_id"] if int(float(operation["can_batch"])) == 0 else f"B_{operation['operation_id']}"
    events.append(
        {
            "event_id": event_id,
            "event_type": "process",
            "operation_id": operation["operation_id"],
            "machine_id": machine_id,
            "start_min": round(start, 3),
            "end_min": round(end, 3),
            "batch_id": batch_id,
        }
    )
    state["machine_end"][machine_id] = end
    state["last_process_end"][machine_id] = end
    state["last_family"][machine_id] = operation["setup_family"]
    state["machine_load"][machine_id] += risk_load
    operator_end = min(end, start + num(operation["operator_minutes"]))
    state["operator_intervals"][operation["operator_skill"]].append((start, operator_end))
    if operation["reticle_id"]:
        state["reticle_intervals"][operation["reticle_id"]].append((start, end))
    return end, machine_id


def find_batch_start(
    data: dict[str, Any],
    state: dict[str, Any],
    operations: list[dict[str, str]],
    machine_id: str,
    ready_time: float,
) -> tuple[float, float] | None:
    machine = data["machines"][machine_id]
    duration = max(event_duration_required(data, operation, machine_id) for operation in operations) + 0.08
    start = max(ready_time, num(machine["available_from"]), state["machine_end"][machine_id])
    setup_family = operations[0]["setup_family"]
    station_type = operations[0]["station_type"]
    last_family = state["last_family"].get(machine_id)
    last_process_end = state["last_process_end"].get(machine_id)
    if last_family and last_process_end is not None:
        start = max(
            start,
            last_process_end + setup_minutes(data, last_family, setup_family, station_type) + 0.08,
        )
    latest = min(data["expiry"].get((operation["operation_id"], machine_id), float("inf")) for operation in operations)
    for _ in range(500):
        end = start + duration
        if end > num(machine["available_to"]) + EPS:
            return None
        if start > latest + EPS:
            return None
        ok, shifted = avoid_maintenance(data, machine_id, start, end)
        if not ok:
            start = shifted
            continue
        temp_intervals = list(state["operator_intervals"][operations[0]["operator_skill"]])
        feasible = True
        shifted_to = start
        for operation in operations:
            operator_end = min(end, start + num(operation["operator_minutes"]))
            ok, shifted = operator_capacity_ok(
                data,
                {"furnace_tech": temp_intervals, operation["operator_skill"]: temp_intervals},
                operation["operator_skill"],
                start,
                operator_end,
            )
            if not ok:
                feasible = False
                shifted_to = max(shifted_to, shifted)
                break
            temp_intervals.append((start, operator_end))
        if not feasible:
            start = shifted_to
            continue
        return start, end
    return None


def schedule_operation_batch(
    data: dict[str, Any],
    state: dict[str, Any],
    operations: list[dict[str, str]],
    ready_times: dict[str, float],
    events: list[dict[str, Any]],
) -> tuple[float, str]:
    if len(operations) == 1:
        return schedule_operation(data, state, operations[0], ready_times[operations[0]["lot_id"]], events)
    ready_time = max(ready_times[operation["lot_id"]] for operation in operations)
    candidates: list[tuple[float, float, str]] = []
    for machine_id in machine_qualified_for(data, operations[0]):
        if any((machine_id, operation["recipe_id"]) not in data["qualifications"] for operation in operations):
            continue
        result = find_batch_start(data, state, operations, machine_id, ready_time)
        if result is None:
            continue
        start, end = result
        last_family = state["last_family"].get(machine_id)
        setup_bias = setup_minutes(data, last_family, operations[0]["setup_family"], operations[0]["station_type"]) if last_family else 0.0
        candidates.append((end + float(state.get("setup_bias_weight", 0.12)) * setup_bias, start, machine_id))
    if not candidates:
        return schedule_operation(data, state, operations[0], ready_times[operations[0]["lot_id"]], events)
    _, start, machine_id = min(candidates)
    result = find_batch_start(data, state, operations, machine_id, ready_time)
    if result is None:
        return schedule_operation(data, state, operations[0], ready_times[operations[0]["lot_id"]], events)
    start, end = result
    batch_id = f"FB{len([event for event in events if event['event_type'] == 'process' and str(event.get('batch_id', '')).startswith('FB')]) + 1:04d}"
    for operation in operations:
        event_id = f"E{len([event for event in events if event['event_type'] == 'process']) + 1:04d}"
        events.append(
            {
                "event_id": event_id,
                "event_type": "process",
                "operation_id": operation["operation_id"],
                "machine_id": machine_id,
                "start_min": round(start, 3),
                "end_min": round(end, 3),
                "batch_id": batch_id,
            }
        )
        operator_end = min(end, start + num(operation["operator_minutes"]))
        state["operator_intervals"][operation["operator_skill"]].append((start, operator_end))
    state["machine_end"][machine_id] = end
    state["last_process_end"][machine_id] = end
    state["last_family"][machine_id] = operations[0]["setup_family"]
    return end, machine_id


def lot_priority_key(data: dict[str, Any], lot_id: str) -> tuple[float, float, str]:
    lot = data["lots"][lot_id]
    hot = int(float(lot["hot_lot"]))
    return (num(lot["release_min"]) - 180.0 * hot, num(lot["due_min"]) / max(num(lot["priority_weight"]), 0.1), lot_id)


def initial_state(data: dict[str, Any], setup_bias_weight: float) -> dict[str, Any]:
    state: dict[str, Any] = {
        "machine_end": defaultdict(float),
        "last_process_end": {},
        "last_family": {},
        "machine_load": defaultdict(float),
        "operator_intervals": defaultdict(list),
        "reticle_intervals": defaultdict(list),
        "setup_bias_weight": setup_bias_weight,
    }
    for machine_id, machine in data["machines"].items():
        state["machine_end"][machine_id] = num(machine["available_from"])
    return state


def build_schedule_for_lot_order(
    data: dict[str, Any],
    lot_order: list[str],
    setup_bias_weight: float,
) -> list[dict[str, Any]]:
    state = initial_state(data, setup_bias_weight)
    events: list[dict[str, Any]] = []
    completion: dict[str, float] = {}
    for lot_id in lot_order:
        lot = data["lots"][lot_id]
        ready = num(lot["release_min"])
        for operation in data["ops_by_lot"][lot_id]:
            min_wait = num(operation["min_wait_after_prev"], 0.0)
            ready = max(ready, completion.get(lot_id, ready) + min_wait)
            end, _ = schedule_operation(data, state, operation, ready, events)
            completion[lot_id] = end
            ready = end
    return sorted(events, key=lambda event: (event["start_min"], event["end_min"], event["event_id"]))


def lot_order_candidates(data: dict[str, Any]) -> list[tuple[str, list[str]]]:
    lots = data["lots"]

    def release(lot_id: str) -> float:
        return num(lots[lot_id]["release_min"])

    def weighted_due(lot_id: str) -> float:
        lot = lots[lot_id]
        return num(lot["due_min"]) / max(num(lot["priority_weight"]), 0.1)

    def hot(lot_id: str) -> int:
        return int(float(lots[lot_id]["hot_lot"]))

    candidates: list[tuple[str, list[str]]] = []
    base_rules = {
        "original_hot_release_due": lambda lot_id: (release(lot_id) - 180.0 * hot(lot_id), weighted_due(lot_id), lot_id),
        "release_due": lambda lot_id: (release(lot_id), weighted_due(lot_id), lot_id),
        "weighted_due_release": lambda lot_id: (weighted_due(lot_id), release(lot_id), lot_id),
        "family_release": lambda lot_id: (lots[lot_id]["product_family"], release(lot_id), weighted_due(lot_id), lot_id),
        "hot_weighted_due": lambda lot_id: (-hot(lot_id), weighted_due(lot_id), release(lot_id), lot_id),
    }
    for name, key in base_rules.items():
        candidates.append((name, sorted(lots, key=key)))

    # Weighted blends explore the practical tradeoff between short flow time and
    # due-date pressure. They are deterministic and cheap, but usually beat a
    # single dispatch rule by a wide margin on this instance.
    for release_weight in (0.2, 0.5, 0.8, 1.1, 1.4):
        for due_weight in (0.15, 0.35, 0.5, 0.8, 1.1):
            for hot_bonus in (0.0, 90.0, 180.0, 260.0):
                name = f"blend_r{release_weight:g}_d{due_weight:g}_h{hot_bonus:g}"
                order = sorted(
                    lots,
                    key=lambda lot_id: (
                        release_weight * release(lot_id)
                        + due_weight * weighted_due(lot_id)
                        - hot_bonus * hot(lot_id),
                        release(lot_id),
                        lot_id,
                    ),
                )
                candidates.append((name, order))

    seen: set[tuple[str, ...]] = set()
    unique: list[tuple[str, list[str]]] = []
    for name, order in candidates:
        signature = tuple(order)
        if signature in seen:
            continue
        seen.add(signature)
        unique.append((name, order))
    return unique


def choose_furnace_batch(
    data: dict[str, Any],
    idx: dict[str, int],
    ready: dict[str, float],
    seed_lot: str,
    window: float,
    max_group_size: int,
) -> list[dict[str, str]]:
    seed_op = data["ops_by_lot"][seed_lot][idx[seed_lot]]
    if seed_op["station_type"] != "furnace" or int(float(seed_op["can_batch"])) != 1:
        return [seed_op]
    group = [seed_op]
    wafer_total = num(data["lots"][seed_lot]["wafer_count"])
    max_wafers = num(seed_op["max_batch_wafers"], wafer_total)
    compatible: list[tuple[float, str, dict[str, str]]] = []
    for lot_id, op_index in idx.items():
        if lot_id == seed_lot or op_index >= len(data["ops_by_lot"][lot_id]):
            continue
        operation = data["ops_by_lot"][lot_id][op_index]
        if operation["station_type"] != "furnace" or int(float(operation["can_batch"])) != 1:
            continue
        if operation["recipe_id"] != seed_op["recipe_id"] or operation["batch_group"] != seed_op["batch_group"]:
            continue
        if ready[lot_id] > ready[seed_lot] + window + EPS:
            continue
        compatible.append((ready[lot_id], lot_id, operation))
    for _, lot_id, operation in sorted(compatible):
        wafers = num(data["lots"][lot_id]["wafer_count"])
        candidate_limit = min(max_wafers, num(operation["max_batch_wafers"], max_wafers))
        if len(group) >= max_group_size or wafer_total + wafers > candidate_limit + EPS:
            continue
        group.append(operation)
        wafer_total += wafers
        max_wafers = candidate_limit
    return group


def build_operation_dispatch_schedule(
    data: dict[str, Any],
    rule: dict[str, float],
) -> list[dict[str, Any]]:
    state = initial_state(data, rule["setup_bias"])
    events: list[dict[str, Any]] = []
    idx = {lot_id: 0 for lot_id in data["lots"]}
    ready = {lot_id: num(lot["release_min"]) for lot_id, lot in data["lots"].items()}
    completion: dict[str, float] = {}
    total_operations = sum(len(rows) for rows in data["ops_by_lot"].values())
    scheduled_operations = 0

    while scheduled_operations < total_operations:
        candidates: list[tuple[tuple[float, ...], str]] = []
        for lot_id, op_index in idx.items():
            if op_index >= len(data["ops_by_lot"][lot_id]):
                continue
            operation = data["ops_by_lot"][lot_id][op_index]
            lot = data["lots"][lot_id]
            priority = max(num(lot["priority_weight"]), 0.1)
            hot = int(float(lot["hot_lot"]))
            station_bonus = -rule["furnace_bonus"] if operation["station_type"] == "furnace" else 0.0
            key = (
                rule["release_weight"] * ready[lot_id]
                + rule["due_weight"] * num(lot["due_min"]) / priority
                + station_bonus
                - rule["hot_bonus"] * hot,
                ready[lot_id],
                num(lot["due_min"]) / priority,
            )
            candidates.append((key, lot_id))
        candidates.sort()
        placed = False
        for _, lot_id in candidates[: int(rule["candidate_scan"])]:
            operation = data["ops_by_lot"][lot_id][idx[lot_id]]
            batch = choose_furnace_batch(
                data,
                idx,
                ready,
                lot_id,
                rule["batch_window"],
                int(rule["max_batch_size"]),
            )
            try:
                end, _ = schedule_operation_batch(data, state, batch, ready, events)
            except Exception:
                continue
            for batched_operation in batch:
                batched_lot = batched_operation["lot_id"]
                completion[batched_lot] = end
                idx[batched_lot] += 1
                scheduled_operations += 1
                if idx[batched_lot] < len(data["ops_by_lot"][batched_lot]):
                    next_op = data["ops_by_lot"][batched_lot][idx[batched_lot]]
                    ready[batched_lot] = max(
                        end + num(next_op["min_wait_after_prev"], 0.0),
                        num(data["lots"][batched_lot]["release_min"]),
                    )
            placed = True
            break
        if not placed:
            # Fall back to the best-ranked candidate and let the normal error
            # surface if the partial sequence is genuinely stuck.
            lot_id = candidates[0][1]
            operation = data["ops_by_lot"][lot_id][idx[lot_id]]
            end, _ = schedule_operation(data, state, operation, ready[lot_id], events)
            completion[lot_id] = end
            idx[lot_id] += 1
            scheduled_operations += 1
            if idx[lot_id] < len(data["ops_by_lot"][lot_id]):
                next_op = data["ops_by_lot"][lot_id][idx[lot_id]]
                ready[lot_id] = max(end + num(next_op["min_wait_after_prev"], 0.0), num(data["lots"][lot_id]["release_min"]))
    return sorted(events, key=lambda event: (event["start_min"], event["end_min"], event["event_id"]))


def operation_dispatch_rules() -> list[tuple[str, dict[str, float]]]:
    rules: list[tuple[str, dict[str, float]]] = []
    for furnace_bonus in (300.0, 450.0, 650.0, 800.0):
        for due_weight in (0.1, 0.2, 0.25, 0.4, 0.65):
            for release_weight in (1.2, 1.5, 1.8, 2.1):
                for batch_window in (90.0, 120.0, 150.0, 210.0):
                    for setup_bias in (0.2, 0.3, 0.45):
                        name = (
                            f"op_fb{furnace_bonus:g}_d{due_weight:g}_r{release_weight:g}"
                            f"_bw{batch_window:g}_sb{setup_bias:g}"
                        )
                        rules.append(
                            (
                                name,
                                {
                                    "furnace_bonus": furnace_bonus,
                                    "due_weight": due_weight,
                                    "release_weight": release_weight,
                                    "hot_bonus": 140.0,
                                    "setup_bias": setup_bias,
                                    "candidate_scan": 32.0,
                                    "batch_window": batch_window,
                                    "max_batch_size": 2.0,
                                },
                            )
                        )
    return rules


def select_best_schedule(data: dict[str, Any], env_dir: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    best_events: list[dict[str, Any]] | None = None
    best_eval: dict[str, Any] | None = None
    best_name = ""
    tested = 0
    feasible = 0
    setup_weights = (0.04, 0.08, 0.12, 0.2, 0.35)

    with tempfile.TemporaryDirectory(prefix="semi_ref_") as temp_dir:
        temp_root = Path(temp_dir)
        for order_name, lot_order in lot_order_candidates(data):
            for setup_weight in setup_weights:
                tested += 1
                try:
                    events = build_schedule_for_lot_order(data, lot_order, setup_weight)
                    candidate_path = temp_root / f"candidate_{tested}.json"
                    write_solution(candidate_path, events)
                    result = evaluate(candidate_path, env_dir)
                except Exception:
                    continue
                if not result.get("feasible"):
                    continue
                feasible += 1
                if best_eval is None or result["objective"] < best_eval["objective"] - 1e-7:
                    best_events = events
                    best_eval = result
                    best_name = f"{order_name};setup_bias={setup_weight:g}"
        for rule_name, rule in operation_dispatch_rules():
            tested += 1
            try:
                events = build_operation_dispatch_schedule(data, rule)
                candidate_path = temp_root / f"candidate_{tested}.json"
                write_solution(candidate_path, events)
                result = evaluate(candidate_path, env_dir)
            except Exception:
                continue
            if not result.get("feasible"):
                continue
            feasible += 1
            if best_eval is None or result["objective"] < best_eval["objective"] - 1e-7:
                best_events = events
                best_eval = result
                best_name = rule_name

    if best_events is None or best_eval is None:
        raise RuntimeError("No feasible reference schedule found")
    return best_events, {
        "candidate": best_name,
        "candidate_count": tested,
        "feasible_candidate_count": feasible,
        "objective": best_eval["objective"],
        "components": best_eval.get("components", {}),
        "diagnostics": best_eval.get("diagnostics", {}),
    }


def build_schedule(data: dict[str, Any], env_dir: Path | None = None) -> list[dict[str, Any]]:
    if env_dir is None:
        env_dir = DEFAULT_ENV_DIR
    events, _ = select_best_schedule(data, env_dir)
    return events


def write_solution(path: Path, events: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"events": events}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Reference heuristic for semiconductor ion implant scheduling.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/app/submissions/solution.json"))
    parser.add_argument("--time-limit", type=float, default=float(os.environ.get("ORCLAW_SOLVE_TIME_LIMIT_SECONDS", "300")))
    parser.add_argument("--mip-gap", type=float, default=float(os.environ.get("ORCLAW_SCIP_GAP", "0.0005")))
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data = load_data(args.env_dir)
    events, selection_summary = select_best_schedule(data, args.env_dir)
    write_solution(args.output, events)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    payload = {
        "status": "heuristic_feasible",
        "objective": evaluation["objective"],
        "total_cost": evaluation["total_cost"],
        "best_bound": None,
        "event_count": len(events),
        "solution_path": str(args.output),
        "time_limit_seconds": args.time_limit,
        "method": "deterministic multi-start dispatch with clean insertion, reticle/operator checks, setup-aware machine choice, and evaluator-screened incumbent selection",
        "selection_summary": selection_summary,
    }
    print(json.dumps(payload, indent=None if args.quiet else 2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

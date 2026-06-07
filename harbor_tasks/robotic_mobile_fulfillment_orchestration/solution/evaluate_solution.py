#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "robotic_mobile_fulfillment_orchestration"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = [
    "row_type",
    "visit_id",
    "order_id",
    "pod_id",
    "sku_id",
    "robot_id",
    "station_id",
    "start_slot",
    "quantity",
]
EPS = 1e-6


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def flag(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    stations = {row["station_id"]: row for row in read_csv(data_dir / "stations.csv")}
    station_windows = read_csv(data_dir / "station_windows.csv")
    zones = {row["zone_id"]: row for row in read_csv(data_dir / "zones.csv")}
    robots = {row["robot_id"]: row for row in read_csv(data_dir / "robots.csv")}
    maintenance_windows = read_csv(data_dir / "robot_maintenance_windows.csv")
    skus = {row["sku_id"]: row for row in read_csv(data_dir / "skus.csv")}
    pods = {row["pod_id"]: row for row in read_csv(data_dir / "pods.csv")}
    orders = {row["order_id"]: row for row in read_csv(data_dir / "orders.csv")}
    order_lines: dict[tuple[str, str], float] = {}
    for row in read_csv(data_dir / "order_lines.csv"):
        order_lines[(row["order_id"], row["sku_id"])] = f(row, "quantity")
    promise_groups = read_csv(data_dir / "promise_groups.csv")
    inventory: dict[tuple[str, str], float] = defaultdict(float)
    for row in read_csv(data_dir / "pod_inventory.csv"):
        inventory[(row["pod_id"], row["sku_id"])] += f(row, "quantity")
    aisle_capacity = {
        (row["aisle_group"], i(row, "slot")): i(row, "capacity")
        for row in read_csv(data_dir / "aisle_capacity.csv")
    }
    return {
        "config": config,
        "stations": stations,
        "station_windows": station_windows,
        "zones": zones,
        "robots": robots,
        "maintenance_windows": maintenance_windows,
        "skus": skus,
        "pods": pods,
        "orders": orders,
        "order_lines": order_lines,
        "promise_groups": promise_groups,
        "inventory": dict(inventory),
        "aisle_capacity": aisle_capacity,
    }


def station_xy(data: dict[str, Any], station_id: str) -> tuple[float, float]:
    row = data["stations"][station_id]
    return f(row, "x"), f(row, "y")


def pod_xy(data: dict[str, Any], pod_id: str) -> tuple[float, float]:
    zone = data["zones"][data["pods"][pod_id]["zone_id"]]
    return f(zone, "x"), f(zone, "y")


def travel_distance(data: dict[str, Any], pod_id: str, station_id: str) -> float:
    px, py = pod_xy(data, pod_id)
    sx, sy = station_xy(data, station_id)
    return abs(px - sx) + abs(py - sy)


def visit_duration(data: dict[str, Any], pod_id: str, station_id: str, total_units: float) -> int:
    distance = travel_distance(data, pod_id, station_id)
    station = data["stations"][station_id]
    travel_slots = int(math.ceil((2.0 * distance) / 28.0))
    pick_slots = int(math.ceil(max(total_units, 0.0) / max(f(station, "max_units_per_visit"), EPS)))
    return max(1, travel_slots + pick_slots)


def visit_energy(data: dict[str, Any], robot_id: str, pod_id: str, station_id: str, total_units: float) -> float:
    robot = data["robots"][robot_id]
    return 2.0 * travel_distance(data, pod_id, station_id) * f(robot, "energy_per_distance") + 1.8 + 0.07 * total_units


def parse_int(text: str, line_no: int, field: str, errors: list[str]) -> int | None:
    try:
        value = int(float(text))
    except Exception:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    if abs(float(text) - value) > EPS:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    return value


def parse_positive_quantity(text: str, line_no: int, errors: list[str]) -> float | None:
    try:
        value = float(text)
    except Exception:
        errors.append(f"Line {line_no}: quantity must be numeric")
        return None
    if not math.isfinite(value) or value <= EPS:
        errors.append(f"Line {line_no}: quantity must be positive")
        return None
    return value


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    visits: dict[str, dict[str, Any]] = {}
    picks: list[dict[str, Any]] = []
    charges: list[dict[str, Any]] = []

    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            visit_id = (row.get("visit_id") or "").strip()
            order_id = (row.get("order_id") or "").strip()
            pod_id = (row.get("pod_id") or "").strip()
            sku_id = (row.get("sku_id") or "").strip()
            robot_id = (row.get("robot_id") or "").strip()
            station_id = (row.get("station_id") or "").strip()
            start_text = (row.get("start_slot") or "").strip()
            quantity_text = (row.get("quantity") or "").strip()

            if row_type == "visit":
                if not visit_id:
                    errors.append(f"Line {line_no}: visit row requires visit_id")
                    continue
                if visit_id in visits:
                    errors.append(f"Line {line_no}: duplicate visit_id {visit_id}")
                    continue
                if order_id or sku_id or quantity_text:
                    errors.append(f"Line {line_no}: visit rows must leave order_id, sku_id, and quantity blank")
                if pod_id not in data["pods"]:
                    errors.append(f"Line {line_no}: unknown pod_id {pod_id}")
                    continue
                if robot_id not in data["robots"]:
                    errors.append(f"Line {line_no}: unknown robot_id {robot_id}")
                    continue
                if station_id not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown station_id {station_id}")
                    continue
                start = parse_int(start_text, line_no, "start_slot", errors)
                if start is None:
                    continue
                visits[visit_id] = {
                    "visit_id": visit_id,
                    "pod_id": pod_id,
                    "robot_id": robot_id,
                    "station_id": station_id,
                    "start_slot": start,
                    "line_no": line_no,
                }
            elif row_type == "pick":
                if pod_id or robot_id or station_id or start_text:
                    errors.append(f"Line {line_no}: pick rows inherit pod, robot, station, and start from visit_id")
                if not visit_id:
                    errors.append(f"Line {line_no}: pick row requires visit_id")
                    continue
                if order_id not in data["orders"]:
                    errors.append(f"Line {line_no}: unknown order_id {order_id}")
                    continue
                if sku_id not in data["skus"]:
                    errors.append(f"Line {line_no}: unknown sku_id {sku_id}")
                    continue
                quantity = parse_positive_quantity(quantity_text, line_no, errors)
                if quantity is None:
                    continue
                picks.append(
                    {
                        "visit_id": visit_id,
                        "order_id": order_id,
                        "sku_id": sku_id,
                        "quantity": quantity,
                        "line_no": line_no,
                    }
                )
            elif row_type == "charge":
                if visit_id or order_id or pod_id or sku_id:
                    errors.append(f"Line {line_no}: charge rows must leave visit_id, order_id, pod_id, and sku_id blank")
                if robot_id not in data["robots"]:
                    errors.append(f"Line {line_no}: unknown robot_id {robot_id}")
                    continue
                if station_id not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown station_id {station_id}")
                    continue
                if i(data["stations"][station_id], "charger_slots") <= 0:
                    errors.append(f"Line {line_no}: station {station_id} has no charger")
                    continue
                start = parse_int(start_text, line_no, "start_slot", errors)
                duration = parse_int(quantity_text, line_no, "charge quantity", errors)
                if start is None or duration is None:
                    continue
                if duration <= 0:
                    errors.append(f"Line {line_no}: charge duration must be positive")
                    continue
                charges.append(
                    {
                        "robot_id": robot_id,
                        "station_id": station_id,
                        "start_slot": start,
                        "duration": duration,
                        "line_no": line_no,
                    }
                )
            else:
                errors.append(f"Line {line_no}: row_type must be visit, pick, or charge")
    for pick in picks:
        if pick["visit_id"] not in visits:
            errors.append(f"Line {pick['line_no']}: pick references unknown visit_id {pick['visit_id']}")
    return {"visits": visits, "picks": picks, "charges": charges}, errors


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    horizon = int(config["planning_horizon_slots"])
    tol = float(config["solution_tolerance"])
    parsed, errors = parse_solution(solution_path, data)
    if not parsed:
        return {"feasible": False, "errors": errors, "error_count": len(errors)}

    visits = parsed["visits"]
    picks = parsed["picks"]
    charges = parsed["charges"]
    picks_by_visit: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for pick in picks:
        picks_by_visit[pick["visit_id"]].append(pick)

    visit_units: dict[str, float] = {}
    visit_finish: dict[str, int] = {}
    visit_hazmat: dict[str, bool] = {}
    visit_foodish: dict[str, bool] = {}
    for visit_id, visit in visits.items():
        units = sum(pick["quantity"] for pick in picks_by_visit.get(visit_id, []))
        if units <= tol:
            errors.append(f"Visit {visit_id}: every visit must include at least one pick")
        visit_units[visit_id] = units
        duration = visit_duration(data, visit["pod_id"], visit["station_id"], units)
        visit["duration"] = duration
        visit["finish_slot"] = visit["start_slot"] + duration
        visit["distance"] = travel_distance(data, visit["pod_id"], visit["station_id"])
        visit["energy"] = visit_energy(data, visit["robot_id"], visit["pod_id"], visit["station_id"], units)
        visit_finish[visit_id] = visit["finish_slot"]
        visit_hazmat[visit_id] = any(flag(data["skus"][pick["sku_id"]], "hazmat") for pick in picks_by_visit.get(visit_id, []))
        visit_foodish[visit_id] = any(data["skus"][pick["sku_id"]]["temperature_class"] == "cold" or not flag(data["skus"][pick["sku_id"]], "hazmat") for pick in picks_by_visit.get(visit_id, []))

    picked: dict[tuple[str, str], float] = defaultdict(float)
    inventory_used: dict[tuple[str, str], float] = defaultdict(float)
    order_station: dict[str, set[str]] = defaultdict(set)
    order_pods: dict[str, set[str]] = defaultdict(set)
    order_first: dict[str, int] = {}
    order_finish: dict[str, int] = {}
    station_order_units: dict[str, float] = defaultdict(float)
    for pick in picks:
        visit = visits.get(pick["visit_id"])
        if not visit:
            continue
        order = data["orders"][pick["order_id"]]
        sku = data["skus"][pick["sku_id"]]
        station = data["stations"][visit["station_id"]]
        pod = data["pods"][visit["pod_id"]]
        if (pick["order_id"], pick["sku_id"]) not in data["order_lines"]:
            errors.append(f"Line {pick['line_no']}: SKU {pick['sku_id']} is not required by order {pick['order_id']}")
        if data["config"]["planning_horizon_slots"] <= visit["start_slot"]:
            errors.append(f"Visit {visit['visit_id']}: start_slot is outside the planning horizon")
        if visit["start_slot"] < i(order, "release_slot"):
            errors.append(f"Line {pick['line_no']}: order {pick['order_id']} is picked before its release slot")
        if order["temperature_class"] == "cold" and not flag(station, "allows_cold"):
            errors.append(f"Line {pick['line_no']}: cold-chain order {pick['order_id']} uses non-cold station {visit['station_id']}")
        if flag(order, "hazmat") and not flag(station, "allows_hazmat"):
            errors.append(f"Line {pick['line_no']}: hazmat order {pick['order_id']} uses non-hazmat station {visit['station_id']}")
        if flag(sku, "fragile") and pod["weight_class"] == "heavy":
            errors.append(f"Line {pick['line_no']}: fragile SKU {pick['sku_id']} cannot be picked from heavy pod {visit['pod_id']}")
        if sku["temperature_class"] == "cold" and pod["temperature_capability"] not in {"cold", "controlled"}:
            errors.append(f"Line {pick['line_no']}: cold SKU {pick['sku_id']} is picked from pod {visit['pod_id']} without cold capability")
        if flag(sku, "hazmat") and pod["temperature_capability"] != "controlled":
            errors.append(f"Line {pick['line_no']}: hazmat SKU {pick['sku_id']} is picked from non-controlled pod {visit['pod_id']}")
        picked[(pick["order_id"], pick["sku_id"])] += pick["quantity"]
        inventory_used[(visit["pod_id"], pick["sku_id"])] += pick["quantity"]
        order_station[pick["order_id"]].add(visit["station_id"])
        order_pods[pick["order_id"]].add(visit["pod_id"])
        order_first[pick["order_id"]] = min(order_first.get(pick["order_id"], visit["start_slot"]), visit["start_slot"])
        order_finish[pick["order_id"]] = max(order_finish.get(pick["order_id"], visit["finish_slot"]), visit["finish_slot"])
        station_order_units[visit["station_id"]] += pick["quantity"]

    for key, required in data["order_lines"].items():
        actual = picked.get(key, 0.0)
        if abs(actual - required) > tol:
            errors.append(f"Order line {key}: picked {actual:.6g}, required {required:.6g}")
    for key in picked:
        if key not in data["order_lines"]:
            errors.append(f"Unexpected picked order line {key}")
    for key, used in inventory_used.items():
        available = data["inventory"].get(key, 0.0)
        if used - available > tol:
            errors.append(f"Inventory {key}: used {used:.6g}, available {available:.6g}")
    for order_id, stations in order_station.items():
        if len(stations) > 1:
            errors.append(f"Order {order_id}: picks are split across stations {sorted(stations)}")
    for order_id, pods in order_pods.items():
        max_split = i(data["orders"][order_id], "max_split_pods")
        if len(pods) > max_split:
            errors.append(f"Order {order_id}: uses {len(pods)} pods but max_split_pods is {max_split}")

    station_slot_visits: dict[tuple[str, int], int] = defaultdict(int)
    pod_slot_visits: dict[tuple[str, int], int] = defaultdict(int)
    aisle_slot_visits: dict[tuple[str, int], int] = defaultdict(int)
    charger_slot_use: dict[tuple[str, int], int] = defaultdict(int)
    robot_events: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for visit in visits.values():
        station = data["stations"][visit["station_id"]]
        pod = data["pods"][visit["pod_id"]]
        if visit["start_slot"] < 0 or visit["finish_slot"] > horizon:
            errors.append(f"Visit {visit['visit_id']}: visit runs outside the planning horizon")
        for slot in range(visit["start_slot"], visit["finish_slot"]):
            station_slot_visits[(visit["station_id"], slot)] += 1
            pod_slot_visits[(visit["pod_id"], slot)] += 1
        zone = data["zones"][pod["zone_id"]]
        for slot in {visit["start_slot"], max(visit["start_slot"], visit["finish_slot"] - 1)}:
            aisle_slot_visits[(zone["aisle_group"], slot)] += 1
        if visit_units[visit["visit_id"]] - f(station, "max_units_per_visit") * visit["duration"] > tol:
            errors.append(f"Visit {visit['visit_id']}: picked units exceed station handling capacity over the visit duration")
        robot_events[visit["robot_id"]].append(
            {
                "kind": "visit",
                "start": visit["start_slot"],
                "finish": visit["finish_slot"],
                "energy_delta": -visit["energy"],
                "station_id": visit["station_id"],
                "visit_id": visit["visit_id"],
                "hazmat": visit_hazmat[visit["visit_id"]],
                "foodish": visit_foodish[visit["visit_id"]],
            }
        )
    for (station_id, slot), count in station_slot_visits.items():
        if count > i(data["stations"][station_id], "pod_visits_per_slot"):
            errors.append(f"Station {station_id} slot {slot}: {count} overlapping visits exceed capacity")
    for (pod_id, slot), count in pod_slot_visits.items():
        if count > 1:
            errors.append(f"Pod {pod_id} slot {slot}: pod is used by {count} visits")
    for (aisle, slot), count in aisle_slot_visits.items():
        cap = data["aisle_capacity"].get((aisle, slot))
        if cap is None:
            errors.append(f"Aisle {aisle} slot {slot}: no capacity row")
        elif count > cap:
            errors.append(f"Aisle {aisle} slot {slot}: {count} visit movements exceed capacity {cap}")

    for pod_id, pod in data["pods"].items():
        pod_visits = sorted((visit for visit in visits.values() if visit["pod_id"] == pod_id), key=lambda item: item["start_slot"])
        for prev, curr in zip(pod_visits, pod_visits[1:]):
            if curr["start_slot"] < prev["finish_slot"] + i(pod, "return_buffer_slots"):
                errors.append(f"Pod {pod_id}: visit {curr['visit_id']} violates return buffer after {prev['visit_id']}")

    for charge in charges:
        if charge["start_slot"] < 0 or charge["start_slot"] + charge["duration"] > horizon:
            errors.append(f"Line {charge['line_no']}: charge session runs outside horizon")
        for slot in range(charge["start_slot"], charge["start_slot"] + charge["duration"]):
            charger_slot_use[(charge["station_id"], slot)] += 1
        robot_events[charge["robot_id"]].append(
            {
                "kind": "charge",
                "start": charge["start_slot"],
                "finish": charge["start_slot"] + charge["duration"],
                "energy_delta": f(data["robots"][charge["robot_id"]], "charge_per_slot") * charge["duration"],
                "station_id": charge["station_id"],
                "visit_id": "",
                "hazmat": False,
                "foodish": False,
            }
        )
    for (station_id, slot), count in charger_slot_use.items():
        if count > i(data["stations"][station_id], "charger_slots"):
            errors.append(f"Station {station_id} slot {slot}: charger use {count} exceeds charger capacity")

    for robot_id, events in robot_events.items():
        robot = data["robots"][robot_id]
        downtime = [
            window for window in data["maintenance_windows"]
            if window["robot_id"] == robot_id
        ]
        events.sort(key=lambda item: (item["start"], item["finish"], item["kind"]))
        battery = f(robot, "initial_battery")
        for idx, event in enumerate(events):
            if event["start"] < i(robot, "shift_start") or event["finish"] > i(robot, "shift_end"):
                errors.append(f"Robot {robot_id}: event at slots {event['start']}-{event['finish']} is outside its shift")
            for window in downtime:
                if event["start"] < i(window, "end_slot") and event["finish"] > i(window, "start_slot"):
                    errors.append(
                        f"Robot {robot_id}: {event['kind']} event at slots {event['start']}-{event['finish']} "
                        f"overlaps maintenance window {i(window, 'start_slot')}-{i(window, 'end_slot')}"
                    )
            if idx > 0:
                prev = events[idx - 1]
                if event["start"] < prev["finish"]:
                    errors.append(f"Robot {robot_id}: overlapping events around slot {event['start']}")
                if prev["kind"] == "visit" and prev["hazmat"] and event["kind"] == "visit" and event["foodish"]:
                    gap = event["start"] - prev["finish"]
                    if gap < int(config["cleaning_buffer_slots"]):
                        errors.append(f"Robot {robot_id}: non-hazmat visit after hazmat work lacks cleaning buffer")
            battery += event["energy_delta"]
            battery = min(battery, f(robot, "battery_capacity"))
            if battery + tol < f(robot, "min_battery"):
                errors.append(f"Robot {robot_id}: battery drops below reserve after event ending at slot {event['finish']}")

    active_orders: dict[tuple[str, int], int] = defaultdict(int)
    for order_id, station_set in order_station.items():
        if not station_set:
            continue
        station_id = next(iter(station_set))
        first = order_first.get(order_id)
        finish = order_finish.get(order_id)
        if first is None or finish is None:
            continue
        for slot in range(first, finish):
            active_orders[(station_id, slot)] += 1
    for window in data["station_windows"]:
        station_id = window["station_id"]
        for slot in range(i(window, "start_slot"), i(window, "end_slot")):
            active = active_orders.get((station_id, slot), 0)
            if active > i(window, "max_active_orders"):
                errors.append(f"Station {station_id} slot {slot}: {active} active orders exceed window limit {i(window, 'max_active_orders')}")

    weights = config["objective_weights"]
    weighted_tardiness = 0.0
    priority_late = 0.0
    split_penalty = 0.0
    promise_group_spread_penalty = 0.0
    completed_orders = 0
    for order_id, order in data["orders"].items():
        finish = order_finish.get(order_id)
        if finish is None:
            continue
        completed_orders += 1
        lateness = max(0.0, finish - i(order, "due_slot"))
        priority_weight = 2.4 if order["priority"] == "priority" else 1.0
        weighted_tardiness += priority_weight * lateness
        split_penalty += max(0, len(order_pods.get(order_id, set())) - 1)
        if order["priority"] == "priority" and lateness > float(config["max_order_lateness_slots_for_priority_orders"]):
            priority_late += lateness - float(config["max_order_lateness_slots_for_priority_orders"])

    promise_groups: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in data["promise_groups"]:
        promise_groups[row["group_id"]].append(row)
    for group_id, rows in promise_groups.items():
        finishes = [order_finish[row["order_id"]] for row in rows if row["order_id"] in order_finish]
        if len(finishes) != len(rows):
            missing = sorted(row["order_id"] for row in rows if row["order_id"] not in order_finish)
            errors.append(f"Promise group {group_id}: missing completed orders {missing}")
            continue
        target_spread = min(i(row, "target_spread_slots") for row in rows)
        spread = max(finishes) - min(finishes)
        promise_group_spread_penalty += max(0.0, spread - target_spread)

    total_visit_distance = sum(visit["distance"] for visit in visits.values())
    total_energy = sum(max(visit.get("energy", 0.0), 0.0) for visit in visits.values())
    total_charge_slots = sum(charge["duration"] for charge in charges)
    station_values = list(station_order_units.values()) or [0.0]
    station_imbalance = max(station_values) - min(station_values)
    peak_congestion = sum(
        max(0, count - 1)
        for (aisle, slot), count in aisle_slot_visits.items()
        if data["aisle_capacity"].get((aisle, slot), 99) <= 1
    )
    objective = (
        weights["weighted_tardiness"] * weighted_tardiness
        + weights["visit_travel"] * total_visit_distance
        + weights["energy_used"] * total_energy
        + weights["station_imbalance"] * station_imbalance
        + weights["charge_time"] * total_charge_slots
        + weights["split_order"] * split_penalty
        + weights["peak_congestion"] * peak_congestion
        + weights["priority_late"] * priority_late
        + weights["promise_group_spread"] * promise_group_spread_penalty
    )

    diagnostics = {
        "orders_completed": completed_orders,
        "visit_count": len(visits),
        "pick_rows": len(picks),
        "charge_rows": len(charges),
        "weighted_tardiness": weighted_tardiness,
        "priority_late_excess": priority_late,
        "promise_group_spread_excess": promise_group_spread_penalty,
        "split_penalty_units": split_penalty,
        "total_visit_distance": total_visit_distance,
        "total_energy_used": total_energy,
        "total_charge_slots": total_charge_slots,
        "station_imbalance_units": station_imbalance,
        "peak_congestion_units": peak_congestion,
    }
    return {
        "feasible": len(errors) == 0,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "diagnostics": diagnostics,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = validate_and_score(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

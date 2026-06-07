#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import tempfile
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    EPS,
    f,
    flag,
    i,
    load_data,
    travel_distance,
    validate_and_score,
    visit_duration,
    visit_energy,
)


def sku_allowed_on_pod(data: dict[str, Any], sku_id: str, pod_id: str) -> bool:
    sku = data["skus"][sku_id]
    pod = data["pods"][pod_id]
    if flag(sku, "fragile") and pod["weight_class"] == "heavy":
        return False
    if sku["temperature_class"] == "cold" and pod["temperature_capability"] not in {"cold", "controlled"}:
        return False
    if flag(sku, "hazmat") and pod["temperature_capability"] != "controlled":
        return False
    return True


def station_allowed_for_order(data: dict[str, Any], order_id: str, station_id: str) -> bool:
    order = data["orders"][order_id]
    station = data["stations"][station_id]
    if order["temperature_class"] == "cold" and not flag(station, "allows_cold"):
        return False
    if flag(order, "hazmat") and not flag(station, "allows_hazmat"):
        return False
    return True


def choose_station(data: dict[str, Any], order_id: str, station_load: dict[str, float]) -> str:
    candidates = [
        station_id
        for station_id in data["stations"]
        if station_allowed_for_order(data, order_id, station_id)
    ]
    return min(candidates, key=lambda sid: (station_load[sid], 0 if sid != "ST_C" else 1, sid))


def build_assignment_model(data: dict[str, Any]) -> tuple[Model, dict[tuple[str, str], object]]:
    model = Model("robotic_fulfillment_order_station_pod_assignment")
    model.hideOutput()
    orders = list(sorted(data["orders"]))
    stations = list(sorted(data["stations"]))
    pods = list(sorted(data["pods"]))
    order_station: dict[tuple[str, str], object] = {}
    pod_used: dict[tuple[str, str], object] = {}
    pick_qty: dict[tuple[str, str, str], object] = {}
    pod_station: dict[tuple[str, str, str], object] = {}

    for order_id in orders:
        for station_id in stations:
            if station_allowed_for_order(data, order_id, station_id):
                order_station[(order_id, station_id)] = model.addVar(vtype="B", name=f"station[{order_id},{station_id}]")
        model.addCons(
            quicksum(order_station[(order_id, station_id)] for station_id in stations if (order_id, station_id) in order_station) == 1.0,
            name=f"one_station[{order_id}]",
        )
        for pod_id in pods:
            pod_used[(order_id, pod_id)] = model.addVar(vtype="B", name=f"pod_used[{order_id},{pod_id}]")
            for station_id in stations:
                if (order_id, station_id) not in order_station:
                    continue
                pod_station[(order_id, pod_id, station_id)] = model.addVar(vtype="B", name=f"pod_station[{order_id},{pod_id},{station_id}]")
                model.addCons(pod_station[(order_id, pod_id, station_id)] <= pod_used[(order_id, pod_id)])
                model.addCons(pod_station[(order_id, pod_id, station_id)] <= order_station[(order_id, station_id)])
                model.addCons(
                    pod_station[(order_id, pod_id, station_id)] >= pod_used[(order_id, pod_id)] + order_station[(order_id, station_id)] - 1.0
                )
        model.addCons(
            quicksum(pod_used[(order_id, pod_id)] for pod_id in pods) <= i(data["orders"][order_id], "max_split_pods"),
            name=f"max_split[{order_id}]",
        )

    for (order_id, sku_id), qty in data["order_lines"].items():
        terms = []
        for pod_id in pods:
            if not sku_allowed_on_pod(data, sku_id, pod_id):
                continue
            var = model.addVar(lb=0.0, name=f"pick_qty[{order_id},{sku_id},{pod_id}]")
            pick_qty[(order_id, sku_id, pod_id)] = var
            model.addCons(var <= qty * pod_used[(order_id, pod_id)], name=f"pick_requires_pod[{order_id},{sku_id},{pod_id}]")
            terms.append(var)
        model.addCons(quicksum(terms) == qty, name=f"line_cover[{order_id},{sku_id}]")

    for pod_id in pods:
        for sku_id in data["skus"]:
            inventory = data["inventory"].get((pod_id, sku_id), 0.0)
            terms = [var for (order_id, line_sku, line_pod), var in pick_qty.items() if line_sku == sku_id and line_pod == pod_id]
            if terms:
                model.addCons(quicksum(terms) <= inventory, name=f"pod_inventory[{pod_id},{sku_id}]")

    objective_terms = []
    for (order_id, pod_id, station_id), var in pod_station.items():
        due_weight = 1.0 + max(0.0, 60.0 - i(data["orders"][order_id], "due_slot")) / 60.0
        objective_terms.append(due_weight * travel_distance(data, pod_id, station_id) * var)
    for (order_id, pod_id), var in pod_used.items():
        objective_terms.append(0.2 * var)
    model.setObjective(quicksum(objective_terms), "minimize")
    return model, order_station


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    model, _order_station = build_assignment_model(data)
    return model


def model_station_override(data: dict[str, Any]) -> dict[str, str] | None:
    model, order_station = build_assignment_model(data)
    model.setParam("limits/time", 20.0)
    model.setParam("limits/gap", 0.02)
    model.optimize()
    if model.getNSols() == 0:
        return None
    result: dict[str, str] = {}
    for (order_id, station_id), var in order_station.items():
        if model.getVal(var) > 0.5:
            result[order_id] = station_id
    return result if result else None


def build_pick_plan(data: dict[str, Any], station_override: dict[str, str] | None = None) -> tuple[list[dict[str, Any]], dict[str, str]]:
    remaining_inventory = defaultdict(float, data["inventory"])
    station_load: dict[str, float] = defaultdict(float)
    orders_sorted = sorted(
        data["orders"].values(),
        key=lambda row: (i(row, "due_slot"), 0 if row["priority"] == "priority" else 1, row["order_id"]),
    )
    planned_visits: list[dict[str, Any]] = []
    order_station: dict[str, str] = {}

    order_lines_by_order: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for (order_id, sku_id), qty in data["order_lines"].items():
        order_lines_by_order[order_id].append((sku_id, qty))

    for order in orders_sorted:
        order_id = order["order_id"]
        station_id = ""
        if station_override and station_override.get(order_id) and station_allowed_for_order(data, order_id, station_override[order_id]):
            station_id = station_override[order_id]
        if not station_id:
            station_id = choose_station(data, order_id, station_load)
        max_split = i(order, "max_split_pods")
        uncovered = {sku_id: qty for sku_id, qty in order_lines_by_order[order_id]}
        selected: dict[str, dict[str, float]] = {}

        while uncovered and len(selected) < max_split:
            best_pod = None
            best_cover: list[tuple[str, float]] = []
            best_score = None
            for pod_id in data["pods"]:
                cover = []
                for sku_id, qty in uncovered.items():
                    if not sku_allowed_on_pod(data, sku_id, pod_id):
                        continue
                    available = remaining_inventory[(pod_id, sku_id)]
                    if available >= qty - EPS:
                        cover.append((sku_id, qty))
                if not cover:
                    continue
                score = (
                    -len(cover),
                    travel_distance(data, pod_id, station_id),
                    sum(remaining_inventory[(pod_id, sku_id)] for sku_id, _qty in cover),
                    pod_id,
                )
                if best_score is None or score < best_score:
                    best_score = score
                    best_pod = pod_id
                    best_cover = cover
            if best_pod is None:
                raise RuntimeError(f"Could not cover order {order_id} within max_split_pods={max_split}")
            selected[best_pod] = {sku_id: qty for sku_id, qty in best_cover}
            for sku_id, qty in best_cover:
                remaining_inventory[(best_pod, sku_id)] -= qty
                uncovered.pop(sku_id, None)

        if uncovered:
            raise RuntimeError(f"Order {order_id} still has uncovered lines: {sorted(uncovered)}")

        order_station[order_id] = station_id
        for pod_id, sku_qty in selected.items():
            units = sum(sku_qty.values())
            planned_visits.append(
                {
                    "order_id": order_id,
                    "station_id": station_id,
                    "pod_id": pod_id,
                    "picks": sku_qty,
                    "release_slot": i(order, "release_slot"),
                    "due_slot": i(order, "due_slot"),
                    "priority": order["priority"],
                    "hazmat": bool(flag(order, "hazmat") or any(flag(data["skus"][sku_id], "hazmat") for sku_id in sku_qty)),
                    "foodish": any(not flag(data["skus"][sku_id], "hazmat") or data["skus"][sku_id]["temperature_class"] == "cold" for sku_id in sku_qty),
                    "units": units,
                }
            )
            station_load[station_id] += units

    planned_visits.sort(key=lambda row: (row["due_slot"], row["release_slot"], 0 if row["priority"] == "priority" else 1, row["station_id"], row["pod_id"]))
    return planned_visits, order_station


class Scheduler:
    def __init__(self, data: dict[str, Any]):
        self.data = data
        self.horizon = int(data["config"]["planning_horizon_slots"])
        self.station_slot: dict[tuple[str, int], int] = defaultdict(int)
        self.pod_slot: dict[tuple[str, int], int] = defaultdict(int)
        self.aisle_slot: dict[tuple[str, int], int] = defaultdict(int)
        self.charger_slot: dict[tuple[str, int], int] = defaultdict(int)
        self.robot_available = {robot_id: i(row, "shift_start") for robot_id, row in data["robots"].items()}
        self.robot_battery = {robot_id: f(row, "initial_battery") for robot_id, row in data["robots"].items()}
        self.robot_last_hazmat_finish = {robot_id: -999 for robot_id in data["robots"]}
        self.pod_available = {pod_id: 0 for pod_id in data["pods"]}
        self.visit_rows: list[dict[str, object]] = []
        self.pick_rows: list[dict[str, object]] = []
        self.charge_rows: list[dict[str, object]] = []
        self.visit_counter = 1

    def aisle_group(self, pod_id: str) -> str:
        pod = self.data["pods"][pod_id]
        return self.data["zones"][pod["zone_id"]]["aisle_group"]

    def overlaps_maintenance(self, robot_id: str, start: int, finish: int) -> bool:
        for window in self.data["maintenance_windows"]:
            if window["robot_id"] != robot_id:
                continue
            if start < i(window, "end_slot") and finish > i(window, "start_slot"):
                return True
        return False

    def can_place_visit(self, robot_id: str, pod_id: str, station_id: str, start: int, units: float, hazmat: bool, foodish: bool) -> bool:
        duration = visit_duration(self.data, pod_id, station_id, units)
        finish = start + duration
        robot = self.data["robots"][robot_id]
        if start < self.robot_available[robot_id] or finish > self.horizon or finish > i(robot, "shift_end"):
            return False
        if self.overlaps_maintenance(robot_id, start, finish):
            return False
        if start < self.pod_available[pod_id]:
            return False
        if foodish and start - self.robot_last_hazmat_finish[robot_id] < int(self.data["config"]["cleaning_buffer_slots"]):
            return False
        station_cap = i(self.data["stations"][station_id], "pod_visits_per_slot")
        for slot in range(start, finish):
            if self.station_slot[(station_id, slot)] >= station_cap:
                return False
            if self.pod_slot[(pod_id, slot)] >= 1:
                return False
        aisle = self.aisle_group(pod_id)
        for slot in {start, max(start, finish - 1)}:
            cap = self.data["aisle_capacity"].get((aisle, slot), 0)
            if self.aisle_slot[(aisle, slot)] >= cap:
                return False
        energy = visit_energy(self.data, robot_id, pod_id, station_id, units)
        if self.robot_battery[robot_id] - energy < f(robot, "min_battery") - EPS:
            return False
        return True

    def place_visit(self, plan: dict[str, Any], robot_id: str, start: int) -> None:
        pod_id = plan["pod_id"]
        station_id = plan["station_id"]
        units = plan["units"]
        duration = visit_duration(self.data, pod_id, station_id, units)
        finish = start + duration
        visit_id = f"V{self.visit_counter:04d}"
        self.visit_counter += 1
        for slot in range(start, finish):
            self.station_slot[(station_id, slot)] += 1
            self.pod_slot[(pod_id, slot)] += 1
        aisle = self.aisle_group(pod_id)
        for slot in {start, max(start, finish - 1)}:
            self.aisle_slot[(aisle, slot)] += 1
        self.robot_available[robot_id] = finish
        self.robot_battery[robot_id] -= visit_energy(self.data, robot_id, pod_id, station_id, units)
        self.pod_available[pod_id] = finish + i(self.data["pods"][pod_id], "return_buffer_slots")
        if plan["hazmat"]:
            self.robot_last_hazmat_finish[robot_id] = finish
        self.visit_rows.append(
            {
                "row_type": "visit",
                "visit_id": visit_id,
                "order_id": "",
                "pod_id": pod_id,
                "sku_id": "",
                "robot_id": robot_id,
                "station_id": station_id,
                "start_slot": start,
                "quantity": "",
            }
        )
        for sku_id, qty in sorted(plan["picks"].items()):
            self.pick_rows.append(
                {
                    "row_type": "pick",
                    "visit_id": visit_id,
                    "order_id": plan["order_id"],
                    "pod_id": "",
                    "sku_id": sku_id,
                    "robot_id": "",
                    "station_id": "",
                    "start_slot": "",
                    "quantity": qty,
                }
            )

    def can_place_charge(self, robot_id: str, station_id: str, start: int, duration: int) -> bool:
        robot = self.data["robots"][robot_id]
        if start < self.robot_available[robot_id] or start + duration > self.horizon or start + duration > i(robot, "shift_end"):
            return False
        if self.overlaps_maintenance(robot_id, start, start + duration):
            return False
        cap = i(self.data["stations"][station_id], "charger_slots")
        for slot in range(start, start + duration):
            if self.charger_slot[(station_id, slot)] >= cap:
                return False
        return True

    def place_charge(self, robot_id: str, station_id: str, start: int, duration: int) -> None:
        for slot in range(start, start + duration):
            self.charger_slot[(station_id, slot)] += 1
        robot = self.data["robots"][robot_id]
        self.robot_available[robot_id] = start + duration
        self.robot_battery[robot_id] = min(f(robot, "battery_capacity"), self.robot_battery[robot_id] + f(robot, "charge_per_slot") * duration)
        self.charge_rows.append(
            {
                "row_type": "charge",
                "visit_id": "",
                "order_id": "",
                "pod_id": "",
                "sku_id": "",
                "robot_id": robot_id,
                "station_id": station_id,
                "start_slot": start,
                "quantity": duration,
            }
        )

    def insert_charge_if_needed(self, robot_id: str, earliest: int, needed_energy: float) -> bool:
        robot = self.data["robots"][robot_id]
        target = min(f(robot, "battery_capacity"), needed_energy + f(robot, "min_battery") + 18.0)
        missing = max(0.0, target - self.robot_battery[robot_id])
        duration = max(1, int(math.ceil(missing / f(robot, "charge_per_slot"))))
        duration = min(duration, 4)
        for start in range(max(earliest, self.robot_available[robot_id]), self.horizon - duration + 1):
            for station_id in sorted(self.data["stations"]):
                if i(self.data["stations"][station_id], "charger_slots") <= 0:
                    continue
                if self.can_place_charge(robot_id, station_id, start, duration):
                    self.place_charge(robot_id, station_id, start, duration)
                    return True
        return False

    def schedule_plan(self, plan: dict[str, Any]) -> None:
        station_id = plan["station_id"]
        pod_id = plan["pod_id"]
        units = plan["units"]
        earliest = max(plan["release_slot"], self.pod_available[pod_id])
        best: tuple[int, str] | None = None
        for _attempt in range(3):
            for robot_id in sorted(self.data["robots"], key=lambda rid: (self.robot_available[rid], -self.robot_battery[rid], rid)):
                start_floor = max(earliest, self.robot_available[robot_id], self.pod_available[pod_id])
                for start in range(start_floor, self.horizon):
                    if self.can_place_visit(robot_id, pod_id, station_id, start, units, plan["hazmat"], plan["foodish"]):
                        finish = start + visit_duration(self.data, pod_id, station_id, units)
                        candidate = (finish, robot_id, start)
                        if best is None or candidate < (best[0], best[1], best[2]):
                            best = candidate  # type: ignore[assignment]
                        break
            if best is not None:
                finish, robot_id, start = best
                self.place_visit(plan, robot_id, start)
                return
            for robot_id in sorted(self.data["robots"], key=lambda rid: (self.robot_available[rid], rid)):
                energy = visit_energy(self.data, robot_id, pod_id, station_id, units)
                if self.robot_battery[robot_id] - energy < f(self.data["robots"][robot_id], "min_battery") - EPS:
                    if self.insert_charge_if_needed(robot_id, max(earliest, self.robot_available[robot_id]), energy):
                        break
        raise RuntimeError(f"Could not schedule visit for order {plan['order_id']} pod {pod_id} at station {station_id}")

    def rows(self) -> list[dict[str, object]]:
        rows = []
        rows.extend(sorted(self.charge_rows, key=lambda row: (row["start_slot"], row["robot_id"], row["station_id"])))
        rows.extend(sorted(self.visit_rows, key=lambda row: (row["start_slot"], row["robot_id"], row["visit_id"])))
        rows.extend(sorted(self.pick_rows, key=lambda row: (row["visit_id"], row["order_id"], row["sku_id"])))
        return rows


def schedule_with_override(data: dict[str, Any], station_override: dict[str, str] | None = None) -> list[dict[str, object]]:
    planned_visits, _order_station = build_pick_plan(data, station_override)
    scheduler = Scheduler(data)
    for plan in planned_visits:
        scheduler.schedule_plan(plan)
    return scheduler.rows()


def solve(env_dir: Path) -> list[dict[str, object]]:
    data = load_data(env_dir)
    candidate_rows = [schedule_with_override(data, None)]
    override = model_station_override(data)
    if override is not None:
        try:
            candidate_rows.append(schedule_with_override(data, override))
        except Exception:
            pass
    if len(candidate_rows) == 1:
        return candidate_rows[0]
    with tempfile.TemporaryDirectory(prefix="robotic_ref_") as temp_dir:
        best_rows = candidate_rows[0]
        best_eval: dict[str, Any] | None = None
        for idx, rows in enumerate(candidate_rows):
            path = Path(temp_dir) / f"candidate_{idx}.csv"
            write_solution(rows, path)
            evaluation = validate_and_score(path, env_dir)
            if evaluation.get("feasible") and (best_eval is None or evaluation["objective"] < best_eval["objective"]):
                best_eval = evaluation
                best_rows = rows
        return best_rows


def write_solution(rows: list[dict[str, object]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["row_type", "visit_id", "order_id", "pod_id", "sku_id", "robot_id", "station_id", "start_slot", "quantity"]
    with output_path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/robotic_mobile_fulfillment_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    rows = solve(args.env_dir)
    write_solution(rows, args.output)
    evaluation = validate_and_score(args.output, args.env_dir)
    payload = {
        "status": "heuristic_feasible" if evaluation.get("feasible") else "heuristic_invalid",
        "objective": evaluation.get("objective"),
        "row_count": len(rows),
        "visit_count": evaluation.get("diagnostics", {}).get("visit_count"),
        "charge_rows": evaluation.get("diagnostics", {}).get("charge_rows"),
        "time_limit": args.time_limit,
        "mip_gap": args.mip_gap,
    }
    print(json.dumps(payload, indent=2, sort_keys=True))
    if not evaluation.get("feasible"):
        raise SystemExit(json.dumps(evaluation, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

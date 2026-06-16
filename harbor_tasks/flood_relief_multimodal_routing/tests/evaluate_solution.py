#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import heapq
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "flood_relief_multimodal_routing"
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


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    staging = {row["node_id"]: row for row in read_csv(data_dir / "staging_points.csv")}
    roads = read_csv(data_dir / "road_edges.csv")
    shelters = {row["shelter_id"]: row for row in read_csv(data_dir / "shelters.csv")}
    priority = {row["priority"]: f(row, "weight") for row in read_csv(data_dir / "priority_weights.csv")}
    drone_options = {
        (row["shelter_id"], row["launch_node"]): row
        for row in read_csv(data_dir / "drone_options.csv")
    }
    boat_times: dict[tuple[str, str], float] = {}
    for row in read_csv(data_dir / "boat_travel.csv"):
        a, b, minutes = row["from_id"], row["to_id"], f(row, "minutes")
        boat_times[a, b] = minutes
        boat_times[b, a] = minutes
    return {
        "config": config,
        "staging": staging,
        "roads": roads,
        "shelters": shelters,
        "priority": priority,
        "drone_options": drone_options,
        "boat_times": boat_times,
    }


def shortest_paths(data: dict[str, Any]) -> dict[tuple[str, str], float]:
    graph: dict[str, list[tuple[str, float]]] = defaultdict(list)
    for row in data["roads"]:
        if int(row["usable_after_flood"]) != 1:
            continue
        a, b, minutes = row["from_node"], row["to_node"], f(row, "travel_minutes")
        graph[a].append((b, minutes))
        graph[b].append((a, minutes))
    distances: dict[tuple[str, str], float] = {}
    for source in data["staging"]:
        heap = [(0.0, source)]
        best = {source: 0.0}
        while heap:
            dist, node = heapq.heappop(heap)
            if dist > best[node] + EPS:
                continue
            for nxt, weight in graph[node]:
                cand = dist + weight
                if cand + EPS < best.get(nxt, float("inf")):
                    best[nxt] = cand
                    heapq.heappush(heap, (cand, nxt))
        for target, dist in best.items():
            distances[source, target] = dist
    return distances


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[list[str], list[dict[str, str]], list[str]]:
    required = ["row_type", "sequence", "node_id", "trip_id", "mode", "shelter_id", "launch_node"]
    errors: list[str] = []
    truck_rows: list[tuple[int, str, int]] = []
    deliveries: list[dict[str, str]] = []
    seen_truck_sequence: set[int] = set()

    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return [], [], [f"Solution columns must be exactly {required}"]
        for line_no, raw in enumerate(reader, start=2):
            row = {key: (raw.get(key) or "").strip() for key in required}
            if not any(row.values()):
                continue
            row_type = row["row_type"].lower()
            if row_type == "truck_stop":
                if row["mode"] or row["trip_id"] or row["shelter_id"] or row["launch_node"]:
                    errors.append(f"Line {line_no}: truck_stop rows must leave trip_id, mode, shelter_id, and launch_node blank")
                try:
                    sequence = int(row["sequence"])
                except ValueError:
                    errors.append(f"Line {line_no}: truck_stop sequence must be an integer")
                    continue
                if sequence in seen_truck_sequence:
                    errors.append(f"Line {line_no}: duplicate truck_stop sequence {sequence}")
                    continue
                seen_truck_sequence.add(sequence)
                if row["node_id"] not in data["staging"]:
                    errors.append(f"Line {line_no}: unknown truck node_id {row['node_id']}")
                    continue
                truck_rows.append((sequence, row["node_id"], line_no))
            elif row_type == "delivery":
                mode = row["mode"].lower()
                if mode not in {"truck", "drone", "boat"}:
                    errors.append(f"Line {line_no}: delivery mode must be truck, drone, or boat")
                    continue
                if row["shelter_id"] not in data["shelters"]:
                    errors.append(f"Line {line_no}: unknown shelter_id {row['shelter_id']}")
                    continue
                if mode == "truck":
                    if row["trip_id"] or row["launch_node"]:
                        errors.append(f"Line {line_no}: truck delivery rows must leave trip_id and launch_node blank")
                    if row["node_id"] not in data["staging"]:
                        errors.append(f"Line {line_no}: truck delivery needs a valid node_id")
                else:
                    if row["node_id"]:
                        if row["launch_node"] and row["node_id"] != row["launch_node"]:
                            errors.append(f"Line {line_no}: drone/boat node_id must match launch_node when provided")
                        elif not row["launch_node"]:
                            row["launch_node"] = row["node_id"]
                    if not row["trip_id"]:
                        errors.append(f"Line {line_no}: drone/boat delivery rows need trip_id")
                    if row["launch_node"] not in data["staging"]:
                        errors.append(f"Line {line_no}: drone/boat delivery needs a valid launch_node")
                    if mode == "boat":
                        try:
                            int(row["sequence"])
                        except ValueError:
                            errors.append(f"Line {line_no}: boat delivery sequence must be an integer within its trip")
                row["_line_no"] = str(line_no)
                deliveries.append(row)
            else:
                errors.append(f"Line {line_no}: row_type must be truck_stop or delivery")

    route = [node for _, node, _ in sorted(truck_rows)]
    return route, deliveries, errors


def boat_leg(data: dict[str, Any], a: str, b: str, errors: list[str], trip_id: str) -> float:
    minutes = data["boat_times"].get((a, b))
    if minutes is None:
        errors.append(f"Boat trip {trip_id}: no listed water travel time from {a} to {b}")
        return 0.0
    return minutes


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    errors: list[str] = []
    route, deliveries, parse_errors = parse_solution(solution_path, data)
    errors.extend(parse_errors)
    depot = config["depot_id"]

    if not route:
        errors.append("Truck route is missing")
    else:
        if route[0] != depot or route[-1] != depot:
            errors.append(f"Truck route must start and end at {depot}")

    visited = set(route)
    delivery_by_shelter: dict[str, dict[str, str]] = {}
    for row in deliveries:
        sid = row["shelter_id"]
        if sid in delivery_by_shelter:
            errors.append(f"Shelter {sid} is delivered more than once")
        delivery_by_shelter[sid] = row
    missing = sorted(set(data["shelters"]) - set(delivery_by_shelter))
    if missing:
        errors.append(f"Missing deliveries for shelters: {', '.join(missing)}")

    distances = shortest_paths(data)
    route_travel = 0.0
    for a, b in zip(route, route[1:]):
        travel = distances.get((a, b))
        if travel is None:
            errors.append(f"No surviving road path from {a} to {b}")
        else:
            route_travel += travel

    by_node = {node: {"truck": [], "drone": [], "boat": []} for node in visited}
    service_completion: dict[str, float] = {}
    risk_penalty = 0.0

    for row in deliveries:
        sid = row["shelter_id"]
        shelter = data["shelters"][sid]
        mode = row["mode"].lower()
        if mode == "truck":
            node = row["node_id"]
            if shelter["area_type"] != "dry":
                errors.append(f"Shelter {sid}: flooded shelters cannot be served by truck")
                continue
            if node != shelter["nearest_dry_node"]:
                errors.append(f"Shelter {sid}: truck service must use nearest dry staging point {shelter['nearest_dry_node']}")
                continue
            if node not in visited:
                errors.append(f"Shelter {sid}: truck delivery node {node} is not in the truck route")
                continue
            by_node[node]["truck"].append(row)
        elif mode == "drone":
            launch = row["launch_node"]
            if launch not in visited:
                errors.append(f"Shelter {sid}: drone launch node {launch} is not in the truck route")
                continue
            staging = data["staging"][launch]
            if staging["launch_clearance"] == "poor":
                errors.append(f"Shelter {sid}: launch node {launch} has poor drone launch clearance")
            option = data["drone_options"].get((sid, launch))
            if option is None:
                errors.append(f"Shelter {sid}: no listed drone option from {launch}")
                continue
            if int(option["payload_feasible"]) != 1 or f(shelter, "demand_kg") > float(config["drone_capacity_kg"]) + EPS:
                errors.append(f"Shelter {sid}: demand exceeds drone payload from {launch}")
            duration = f(option, "flight_minutes") + float(config["drone_setup_minutes"]) + f(option, "landing_risk") * float(config["risk_penalty_minutes_per_point"])
            if duration > float(config["drone_endurance_minutes"]) + EPS:
                errors.append(f"Shelter {sid}: drone sortie from {launch} exceeds endurance")
            risk_penalty += f(option, "landing_risk") * float(config["risk_penalty_minutes_per_point"])
            row["_duration"] = f"{duration:.6f}"
            by_node[launch]["drone"].append(row)
        elif mode == "boat":
            launch = row["launch_node"]
            if launch not in visited:
                errors.append(f"Shelter {sid}: boat launch node {launch} is not in the truck route")
                continue
            if int(data["staging"][launch]["boat_ramp"]) != 1:
                errors.append(f"Shelter {sid}: launch node {launch} has no boat ramp")
            if shelter["area_type"] != "flooded":
                errors.append(f"Shelter {sid}: boat can serve only flooded shelters")
            by_node[launch]["boat"].append(row)

    time_at_arrival: dict[str, float] = {}
    current = 0.0
    for idx, node in enumerate(route):
        if idx > 0:
            current += distances.get((route[idx - 1], node), 0.0)
        time_at_arrival[node] = min(time_at_arrival.get(node, float("inf")), current)
        node_rows = by_node.get(node, {"truck": [], "drone": [], "boat": []})
        staging = data["staging"].get(node, {})
        fixed = float(config["truck_fixed_stop_minutes"]) + float(staging.get("handling_minutes", 0) or 0)

        truck_elapsed = 0.0
        for row in node_rows["truck"]:
            sid = row["shelter_id"]
            truck_elapsed += f(data["shelters"][sid], "demand_kg") * float(config["truck_service_minutes_per_kg"])
            service_completion[sid] = current + fixed + truck_elapsed

        drone_elapsed = 0.0
        for row in sorted(node_rows["drone"], key=lambda item: item["trip_id"]):
            drone_elapsed += float(row.get("_duration", "0"))
            service_completion[row["shelter_id"]] = current + fixed + drone_elapsed

        boat_elapsed = 0.0
        grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
        for row in node_rows["boat"]:
            grouped[row["trip_id"]].append(row)
        for trip_id in sorted(grouped):
            trip_rows = sorted(grouped[trip_id], key=lambda item: int(item["sequence"]))
            total_weight = sum(f(data["shelters"][row["shelter_id"]], "demand_kg") for row in trip_rows)
            if total_weight > float(config["boat_capacity_kg"]) + EPS:
                errors.append(f"Boat trip {trip_id}: payload {total_weight:.2f} exceeds capacity")
            leg_time = 0.0
            cursor = node
            for row in trip_rows:
                sid = row["shelter_id"]
                leg_time += boat_leg(data, cursor, sid, errors, trip_id)
                cursor = sid
                service_completion[sid] = current + fixed + boat_elapsed + float(config["boat_setup_minutes"]) + leg_time
            leg_time += boat_leg(data, cursor, node, errors, trip_id)
            duration = float(config["boat_setup_minutes"]) + leg_time + len(trip_rows) * float(config["boat_unload_minutes_per_shelter"])
            if duration > float(config["boat_trip_limit_minutes"]) + EPS:
                errors.append(f"Boat trip {trip_id}: duration {duration:.2f} exceeds trip limit")
            boat_elapsed += duration

        current += fixed + max(truck_elapsed, drone_elapsed, boat_elapsed)

    lateness = 0.0
    for sid, shelter in data["shelters"].items():
        completion = service_completion.get(sid)
        if completion is None:
            continue
        late = max(0.0, completion - f(shelter, "deadline_minutes"))
        lateness += late * data["priority"][shelter["priority"]]

    weighted_late_penalty = lateness * float(config["late_penalty_per_weighted_minute"])
    objective = current + weighted_late_penalty
    result = {
        "feasible": len(errors) == 0,
        "errors": errors[:100],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "completion_time": current,
        "route_travel_time": route_travel,
        "weighted_lateness": lateness,
        "weighted_late_penalty": weighted_late_penalty,
        "risk_penalty_minutes": risk_penalty,
        "delivered_shelters": len(service_completion),
    }
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

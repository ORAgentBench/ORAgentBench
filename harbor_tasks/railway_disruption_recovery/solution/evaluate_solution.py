#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "railway_disruption_recovery"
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


def truthy(value: str) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    stations = {row["station_id"]: row for row in read_csv(data_dir / "stations.csv")}
    station_order = sorted(stations, key=lambda sid: int(stations[sid]["order_index"]))
    segments = {row["segment_id"]: row for row in read_csv(data_dir / "segments.csv")}
    segment_by_pair: dict[tuple[str, str], dict[str, str]] = {}
    for row in segments.values():
        a, b = row["from_station"], row["to_station"]
        segment_by_pair[a, b] = row
        segment_by_pair[b, a] = row
    disruptions = read_csv(data_dir / "disruption_windows.csv")
    trains = {row["train_id"]: row for row in read_csv(data_dir / "trains.csv")}
    rolling_stock = {row["rolling_stock_id"]: row for row in read_csv(data_dir / "rolling_stock.csv")}
    crews = {row["crew_id"]: row for row in read_csv(data_dir / "crews.csv")}
    throats = {(row["station_id"], row["side"]): row for row in read_csv(data_dir / "station_throats.csv")}
    connections = read_csv(data_dir / "passenger_connections.csv")
    return {
        "config": config,
        "stations": stations,
        "station_order": station_order,
        "segments": segments,
        "segment_by_pair": segment_by_pair,
        "disruptions": disruptions,
        "trains": trains,
        "rolling_stock": rolling_stock,
        "crews": crews,
        "throats": throats,
        "connections": connections,
    }


def station_path(data: dict[str, Any], origin: str, destination: str) -> list[str]:
    order = data["station_order"]
    i, j = order.index(origin), order.index(destination)
    if i <= j:
        return order[i : j + 1]
    return list(reversed(order[j : i + 1]))


def planned_events(data: dict[str, Any], train: dict[str, str], final_station: str | None = None) -> list[dict[str, float | str | int]]:
    destination = final_station or train["destination"]
    path = station_path(data, train["origin"], destination)
    t = f(train, "planned_departure")
    events: list[dict[str, float | str | int]] = []
    for index, station in enumerate(path):
        arrival = t if index == 0 else t
        departure = arrival + f(train, "min_dwell_minutes") if index < len(path) - 1 else arrival
        events.append({"station_id": station, "arrival": arrival, "departure": departure, "platform": 1})
        if index < len(path) - 1:
            seg = data["segment_by_pair"][station, path[index + 1]]
            t = departure + f(seg, "run_minutes")
    return events


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    errors: list[str] = []
    try:
        payload = json.loads(solution_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {}, [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict) or not isinstance(payload.get("trains"), list):
        return {}, ["Solution JSON must contain a 'trains' list"]
    parsed: dict[str, dict[str, Any]] = {}
    for idx, item in enumerate(payload["trains"]):
        if not isinstance(item, dict):
            errors.append(f"trains[{idx}] must be an object")
            continue
        tid = str(item.get("train_id", "")).strip()
        if tid not in data["trains"]:
            errors.append(f"trains[{idx}] has unknown train_id {tid}")
            continue
        if tid in parsed:
            errors.append(f"Train {tid} appears more than once")
            continue
        status = str(item.get("status", "")).strip().lower()
        if status not in {"run", "short_turn", "cancel"}:
            errors.append(f"Train {tid}: status must be run, short_turn, or cancel")
            continue
        unit = str(item.get("rolling_stock_id", "")).strip()
        crew = str(item.get("crew_id", "")).strip()
        if status != "cancel" and unit not in data["rolling_stock"]:
            errors.append(f"Train {tid}: unknown rolling_stock_id {unit}")
        if status != "cancel" and crew not in data["crews"]:
            errors.append(f"Train {tid}: unknown crew_id {crew}")
        events = item.get("events")
        if not isinstance(events, list):
            errors.append(f"Train {tid}: events must be a list")
            events = []
        parsed_events = []
        for event_index, event in enumerate(events):
            if not isinstance(event, dict):
                errors.append(f"Train {tid}: events[{event_index}] must be an object")
                continue
            station = str(event.get("station_id", "")).strip()
            if station not in data["stations"]:
                errors.append(f"Train {tid}: unknown station_id {station}")
                continue
            try:
                arrival = float(event.get("arrival"))
                departure = float(event.get("departure"))
                platform = int(event.get("platform"))
            except Exception:
                errors.append(f"Train {tid}: event at {station} has invalid numeric fields")
                continue
            if not (math.isfinite(arrival) and math.isfinite(departure)):
                errors.append(f"Train {tid}: event at {station} has non-finite times")
                continue
            parsed_events.append({"station_id": station, "arrival": arrival, "departure": departure, "platform": platform})
        parsed[tid] = {
            "train_id": tid,
            "status": status,
            "rolling_stock_id": unit,
            "crew_id": crew,
            "events": parsed_events,
        }
    missing = sorted(set(data["trains"]) - set(parsed))
    if missing:
        errors.append(f"Missing train plans for: {', '.join(missing)}")
    return parsed, errors


def intervals_overlap(a_start: float, a_end: float, b_start: float, b_end: float, gap: float = 0.0) -> bool:
    return a_start < b_end + gap - EPS and b_start < a_end + gap - EPS


def importance_weight(value: str) -> float:
    return {"critical": 1.5, "remote": 1.2, "standard": 1.0}.get(value, 1.0)


def side_between(data: dict[str, Any], station: str, other: str) -> str:
    order = data["station_order"]
    return "east" if order.index(other) > order.index(station) else "west"


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    trains, errors = parse_solution(solution_path, data)
    platform_occupancy: dict[tuple[str, int], list[tuple[float, float, str]]] = defaultdict(list)
    segment_use: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    throat_use: dict[str, list[tuple[float, str]]] = defaultdict(list)
    served_station_times: dict[tuple[str, str], tuple[float, float]] = {}
    train_final_arrivals: dict[str, float] = {}
    delay_cost = 0.0
    cancel_cost = 0.0
    short_turn_cost = 0.0
    swap_cost = 0.0
    crew_swap_cost = 0.0

    for tid, sol in trains.items():
        train = data["trains"][tid]
        status = sol["status"]
        events = sol["events"]
        if status == "cancel":
            if events:
                errors.append(f"Train {tid}: cancelled trains must not include events")
            cancel_cost += f(train, "demand") * float(config["cancellation_cost_per_passenger"]) * f(train, "priority")
            continue
        if status == "short_turn" and not truthy(train["allow_short_turn"]):
            errors.append(f"Train {tid}: short_turn is not allowed")
        if status == "run" and len(events) == 0:
            errors.append(f"Train {tid}: running train has no events")
            continue
        if status == "short_turn" and len(events) == 0:
            errors.append(f"Train {tid}: short-turned train has no events")
            continue
        final_station = events[-1]["station_id"] if events else train["destination"]
        if status == "run" and final_station != train["destination"]:
            errors.append(f"Train {tid}: run train must end at {train['destination']}")
        if status == "short_turn":
            if final_station == train["destination"]:
                errors.append(f"Train {tid}: short_turn must end before the original destination")
            elif not truthy(data["stations"][final_station]["can_turnback"]):
                errors.append(f"Train {tid}: final station {final_station} cannot turn trains")
            short_turn_cost += f(train, "demand") * float(config["short_turn_cost_per_passenger"]) * f(train, "priority")

        expected_path = station_path(data, train["origin"], final_station)
        actual_path = [event["station_id"] for event in events]
        if actual_path != expected_path:
            errors.append(f"Train {tid}: station path must be {'-'.join(expected_path)}, got {'-'.join(actual_path)}")
            continue
        if sol["rolling_stock_id"] != train["preferred_unit"]:
            swap_cost += float(config["rolling_stock_swap_cost"])
        if sol.get("crew_id") != train.get("preferred_crew"):
            crew_swap_cost += float(config["crew_swap_cost"])
        for idx, event in enumerate(events):
            station = event["station_id"]
            if event["arrival"] < -EPS or event["departure"] < event["arrival"] - EPS:
                errors.append(f"Train {tid}: invalid times at {station}")
            if idx < len(events) - 1 and event["departure"] < event["arrival"] + f(train, "min_dwell_minutes") - EPS:
                errors.append(f"Train {tid}: dwell too short at {station}")
            platform_count = int(data["stations"][station]["platform_count"])
            if event["platform"] < 1 or event["platform"] > platform_count:
                errors.append(f"Train {tid}: platform {event['platform']} does not exist at {station}")
            platform_occupancy[station, event["platform"]].append((event["arrival"], event["departure"], tid))
            served_station_times[tid, station] = (event["arrival"], event["departure"])

        for left, right in zip(events, events[1:]):
            seg = data["segment_by_pair"].get((left["station_id"], right["station_id"]))
            if seg is None:
                errors.append(f"Train {tid}: no segment from {left['station_id']} to {right['station_id']}")
                continue
            if right["arrival"] < left["departure"] + f(seg, "run_minutes") - EPS:
                errors.append(f"Train {tid}: running time too short on {seg['segment_id']}")
            for window in data["disruptions"]:
                if window["segment_id"] == seg["segment_id"] and intervals_overlap(left["departure"], right["arrival"], f(window, "start_minute"), f(window, "end_minute")):
                    errors.append(f"Train {tid}: uses disrupted segment {seg['segment_id']} during blocked window")
            segment_use[seg["conflict_group"]].append((left["departure"], right["arrival"], tid))
            left_side = side_between(data, left["station_id"], right["station_id"])
            right_side = side_between(data, right["station_id"], left["station_id"])
            left_throat = data["throats"].get((left["station_id"], left_side))
            right_throat = data["throats"].get((right["station_id"], right_side))
            if left_throat is not None:
                throat_use[left_throat["route_group"]].append((left["departure"], tid))
            if right_throat is not None:
                throat_use[right_throat["route_group"]].append((right["arrival"], tid))
        if events:
            final_arrival = events[-1]["arrival"]
            train_final_arrivals[tid] = final_arrival
            planned_final = float(planned_events(data, train, final_station)[-1]["arrival"])
            delay_cost += max(0.0, final_arrival - planned_final) * f(train, "priority") * float(config["delay_cost_per_priority_minute"])

    for (station, platform), rows in platform_occupancy.items():
        gap = f(data["stations"][station], "min_platform_gap_minutes")
        ordered = sorted(rows)
        for prev, nxt in zip(ordered, ordered[1:]):
            if intervals_overlap(prev[0], prev[1], nxt[0], nxt[1], gap):
                errors.append(f"Platform conflict at {station} platform {platform}: {prev[2]} and {nxt[2]}")

    for group, rows in segment_use.items():
        headway = max(f(seg, "min_headway_minutes") for seg in data["segments"].values() if seg["conflict_group"] == group)
        ordered = sorted(rows)
        for prev, nxt in zip(ordered, ordered[1:]):
            if nxt[0] < prev[0] + headway - EPS:
                errors.append(f"Headway conflict on {group}: {prev[2]} and {nxt[2]}")

    throat_gap_by_group = {
        row["route_group"]: f(row, "min_route_gap_minutes")
        for row in data["throats"].values()
    }
    for group, rows in throat_use.items():
        gap = throat_gap_by_group[group]
        ordered = sorted(rows)
        for prev, nxt in zip(ordered, ordered[1:]):
            if nxt[0] < prev[0] + gap - EPS:
                errors.append(f"Station throat conflict on {group}: {prev[1]} and {nxt[1]}")

    trains_by_unit: dict[str, list[tuple[float, str, dict[str, Any]]]] = defaultdict(list)
    for tid, sol in trains.items():
        if sol["status"] == "cancel" or not sol["events"]:
            continue
        trains_by_unit[sol["rolling_stock_id"]].append((sol["events"][0]["departure"], tid, sol))
    for unit_id, rows in trains_by_unit.items():
        unit = data["rolling_stock"][unit_id]
        current_station = unit["initial_station"]
        ready_time = f(unit, "ready_time")
        for _, tid, sol in sorted(rows):
            train = data["trains"][tid]
            first, last = sol["events"][0], sol["events"][-1]
            if first["station_id"] != current_station:
                errors.append(f"Rolling stock {unit_id}: train {tid} starts at {first['station_id']} but unit is at {current_station}")
            if first["departure"] < ready_time - EPS:
                errors.append(f"Rolling stock {unit_id}: train {tid} departs before unit is ready")
            if f(train, "demand") > f(unit, "capacity") + EPS:
                errors.append(f"Rolling stock {unit_id}: train {tid} demand exceeds capacity")
            current_station = last["station_id"]
            ready_time = last["arrival"] + f(unit, "min_turn_minutes")

    trains_by_crew: dict[str, list[tuple[float, str, dict[str, Any]]]] = defaultdict(list)
    for tid, sol in trains.items():
        if sol["status"] == "cancel" or not sol["events"]:
            continue
        trains_by_crew[sol["crew_id"]].append((sol["events"][0]["departure"], tid, sol))
    for crew_id, rows in trains_by_crew.items():
        crew = data["crews"][crew_id]
        current_station = crew["initial_station"]
        ready_time = f(crew, "ready_time")
        directions = set(crew["qualified_directions"].split("|"))
        for _, tid, sol in sorted(rows):
            train = data["trains"][tid]
            first, last = sol["events"][0], sol["events"][-1]
            if train["direction"] not in directions:
                errors.append(f"Crew {crew_id}: not qualified for train {tid} direction {train['direction']}")
            if first["station_id"] != current_station:
                errors.append(f"Crew {crew_id}: train {tid} starts at {first['station_id']} but crew is at {current_station}")
            if first["departure"] < ready_time - EPS:
                errors.append(f"Crew {crew_id}: train {tid} departs before crew is ready/rested")
            duty = last["arrival"] - first["departure"]
            if duty > f(crew, "max_single_train_duty_minutes") + EPS:
                errors.append(f"Crew {crew_id}: train {tid} duty {duty:.2f} exceeds limit")
            current_station = last["station_id"]
            ready_time = last["arrival"] + f(crew, "min_rest_minutes")

    connection_cost = 0.0
    missed_connections = 0
    for row in data["connections"]:
        conn_weight = importance_weight(row["importance"])
        from_key = (row["from_train"], row["station_id"])
        to_key = (row["to_train"], row["station_id"])
        if from_key not in served_station_times or to_key not in served_station_times:
            missed_connections += 1
            connection_cost += f(row, "passengers") * float(config["missed_connection_cost_per_passenger"]) * conn_weight
            continue
        from_arrival = served_station_times[from_key][0]
        to_departure = served_station_times[to_key][1]
        if to_departure < from_arrival + f(row, "min_transfer_minutes") - EPS:
            missed_connections += 1
            connection_cost += f(row, "passengers") * float(config["missed_connection_cost_per_passenger"]) * conn_weight

    objective = delay_cost + cancel_cost + short_turn_cost + swap_cost + crew_swap_cost + connection_cost
    return {
        "feasible": len(errors) == 0,
        "errors": errors[:120],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "delay_cost": delay_cost,
        "cancel_cost": cancel_cost,
        "short_turn_cost": short_turn_cost,
        "connection_cost": connection_cost,
        "swap_cost": swap_cost,
        "crew_swap_cost": crew_swap_cost,
        "missed_connections": missed_connections,
        "run_trains": sum(1 for sol in trains.values() if sol["status"] != "cancel"),
    }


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

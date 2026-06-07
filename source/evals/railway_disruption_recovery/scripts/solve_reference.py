#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    evaluate,
    f,
    load_data,
    planned_events,
    side_between,
    station_path,
)


def interval_hits_window(start: float, end: float, win_start: float, win_end: float) -> bool:
    return start < win_end - 1e-6 and win_start < end - 1e-6


def assign_platform(
    station: str,
    arrival: float,
    departure: float,
    platform_busy: dict[tuple[str, int], list[tuple[float, float]]],
    data: dict[str, Any],
) -> tuple[float, float, int]:
    gap = f(data["stations"][station], "min_platform_gap_minutes")
    duration = max(0.0, departure - arrival)
    best_platform = 1
    best_arrival = float("inf")
    for platform in range(1, int(data["stations"][station]["platform_count"]) + 1):
        t = arrival
        for used_start, used_end in sorted(platform_busy[station, platform]):
            if t + duration <= used_start - gap + 1e-6:
                break
            if t < used_end + gap:
                t = used_end + gap
        if t < best_arrival - 1e-6:
            best_arrival = t
            best_platform = platform
    best_departure = best_arrival + duration
    platform_busy[station, best_platform].append((best_arrival, best_departure))
    return best_arrival, best_departure, best_platform


def throat_group(data: dict[str, Any], station: str, side: str) -> tuple[str, float] | None:
    row = data["throats"].get((station, side))
    if row is None:
        return None
    return row["route_group"], f(row, "min_route_gap_minutes")


def schedule_train(
    train: dict[str, str],
    unit_ready: dict[str, tuple[str, float]],
    crew_ready: dict[str, tuple[str, float]],
    segment_release: dict[str, float],
    throat_release: dict[str, float],
    platform_busy: dict[tuple[str, int], list[tuple[float, float]]],
    data: dict[str, Any],
) -> dict[str, Any]:
    unit_candidates = [
        (0 if unit_id == train["preferred_unit"] else 1, ready, unit_id)
        for unit_id, (station, ready) in unit_ready.items()
        if station == train["origin"] and f(data["rolling_stock"][unit_id], "capacity") + 1e-6 >= f(train, "demand")
    ]
    if not unit_candidates:
        return {"train_id": train["train_id"], "status": "cancel", "rolling_stock_id": "", "crew_id": "", "events": []}
    _, ready_time, unit_id = min(unit_candidates)
    crew_candidates = [
        (0 if crew_id == train["preferred_crew"] else 1, ready, crew_id)
        for crew_id, (station, ready) in crew_ready.items()
        if station == train["origin"]
        and train["direction"] in set(data["crews"][crew_id]["qualified_directions"].split("|"))
    ]
    if not crew_candidates:
        return {"train_id": train["train_id"], "status": "cancel", "rolling_stock_id": "", "crew_id": "", "events": []}
    _, crew_time, crew_id = min(crew_candidates)
    path = station_path(data, train["origin"], train["destination"])
    arrival = max(f(train, "planned_departure"), ready_time, crew_time)
    events: list[dict[str, Any]] = []

    for idx, station in enumerate(path):
        if idx == 0:
            pass
        dwell = f(train, "min_dwell_minutes") if idx < len(path) - 1 else 0.0
        departure = arrival + dwell
        arrival, departure, platform = assign_platform(station, arrival, departure, platform_busy, data)
        events.append(
            {
                "station_id": station,
                "arrival": round(arrival, 3),
                "departure": round(departure, 3),
                "platform": platform,
            }
        )
        if idx == len(path) - 1:
            break

        next_station = path[idx + 1]
        seg = data["segment_by_pair"][station, next_station]
        run = f(seg, "run_minutes")
        depart = departure
        changed = True
        while changed:
            changed = False
            depart_side = side_between(data, station, next_station)
            arrive_side = side_between(data, next_station, station)
            depart_throat = throat_group(data, station, depart_side)
            arrive_throat = throat_group(data, next_station, arrive_side)
            if depart_throat is not None:
                release = throat_release.get(depart_throat[0], -math.inf)
                if depart < release - 1e-6:
                    depart = release
                    changed = True
            for window in data["disruptions"]:
                if window["segment_id"] != seg["segment_id"]:
                    continue
                if interval_hits_window(depart, depart + run, f(window, "start_minute"), f(window, "end_minute")):
                    depart = f(window, "end_minute")
                    changed = True
            release = segment_release.get(seg["conflict_group"], -math.inf)
            if depart < release - 1e-6:
                depart = release
                changed = True
            if arrive_throat is not None:
                release = throat_release.get(arrive_throat[0], -math.inf)
                if depart + run < release - 1e-6:
                    depart = release - run
                    changed = True
        if depart > events[-1]["departure"] + 1e-6:
            # Waiting at the current station extends occupancy, so reassign the
            # event to a platform that can hold the train for the longer dwell.
            old = events.pop()
            platform_busy[station, old["platform"]].remove((old["arrival"], old["departure"]))
            arrival2, departure2, platform2 = assign_platform(station, old["arrival"], depart, platform_busy, data)
            depart = departure2
            events.append(
                {
                    "station_id": station,
                    "arrival": round(arrival2, 3),
                    "departure": round(departure2, 3),
                    "platform": platform2,
                }
            )
        segment_release[seg["conflict_group"]] = depart + f(seg, "min_headway_minutes")
        depart_throat = throat_group(data, station, side_between(data, station, next_station))
        arrive_throat = throat_group(data, next_station, side_between(data, next_station, station))
        if depart_throat is not None:
            throat_release[depart_throat[0]] = depart + depart_throat[1]
        if arrive_throat is not None:
            throat_release[arrive_throat[0]] = depart + run + arrive_throat[1]
        arrival = depart + run

    unit_ready[unit_id] = (events[-1]["station_id"], events[-1]["arrival"] + f(data["rolling_stock"][unit_id], "min_turn_minutes"))
    crew_ready[crew_id] = (events[-1]["station_id"], events[-1]["arrival"] + f(data["crews"][crew_id], "min_rest_minutes"))
    return {"train_id": train["train_id"], "status": "run", "rolling_stock_id": unit_id, "crew_id": crew_id, "events": events}


def build_solution_for_order(data: dict[str, Any], ordered_trains: list[dict[str, str]]) -> dict[str, Any]:
    unit_ready = {
        unit_id: (row["initial_station"], f(row, "ready_time"))
        for unit_id, row in data["rolling_stock"].items()
    }
    crew_ready = {
        crew_id: (row["initial_station"], f(row, "ready_time"))
        for crew_id, row in data["crews"].items()
    }
    segment_release: dict[str, float] = {}
    throat_release: dict[str, float] = {}
    platform_busy: dict[tuple[str, int], list[tuple[float, float]]] = defaultdict(list)
    solution = {"trains": []}

    for train in ordered_trains:
        solution["trains"].append(
            schedule_train(train, unit_ready, crew_ready, segment_release, throat_release, platform_busy, data)
        )
    by_id = {item["train_id"]: item for item in solution["trains"]}
    solution["trains"] = [by_id[tid] for tid in sorted(data["trains"])]
    return solution


def dispatch_orders(data: dict[str, Any]) -> list[tuple[str, list[dict[str, str]]]]:
    trains = list(data["trains"].values())
    connected = {row["from_train"] for row in data["connections"] if row["importance"] == "critical"}
    connected.update(row["to_train"] for row in data["connections"] if row["importance"] == "critical")
    return [
        ("planned", sorted(trains, key=lambda row: (f(row, "planned_departure"), row["train_id"]))),
        ("priority", sorted(trains, key=lambda row: (-f(row, "priority"), f(row, "planned_departure"), row["train_id"]))),
        (
            "connection_protection",
            sorted(
                trains,
                key=lambda row: (
                    0 if row["train_id"] in connected else 1,
                    f(row, "planned_departure"),
                    -f(row, "priority"),
                    row["train_id"],
                ),
            ),
        ),
        (
            "westbound_first_at_bridge",
            sorted(
                trains,
                key=lambda row: (
                    0 if row["direction"] == "west" and f(row, "planned_departure") < 180 else 1,
                    f(row, "planned_departure"),
                    row["train_id"],
                ),
            ),
        ),
    ]


def solve(env_dir: Path, output: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    best_payload: dict[str, Any] | None = None
    best_result: dict[str, Any] | None = None
    best_name = ""
    scratch = output.with_suffix(".candidate.json")
    for name, order in dispatch_orders(data):
        candidate = build_solution_for_order(data, order)
        scratch.write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        result = evaluate(scratch, env_dir)
        if result.get("feasible") and (
            best_result is None or float(result["objective"]) < float(best_result.get("objective", math.inf))
        ):
            best_payload = candidate
            best_result = result
            best_name = name

    if best_payload is None or best_result is None:
        best_payload = build_solution_for_order(data, dispatch_orders(data)[0][1])
        scratch.write_text(json.dumps(best_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        best_result = evaluate(scratch, env_dir)
        best_name = "fallback_planned"

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(best_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    result = evaluate(output, env_dir)
    if scratch.exists():
        scratch.unlink()
    planned_delay_lb = 0.0
    for train in data["trains"].values():
        planned_delay_lb += 0.0 * float(planned_events(data, train)[-1]["arrival"])
    return {
        "status": "heuristic_feasible" if result.get("feasible") else "heuristic_invalid",
        "objective": result.get("objective"),
        "best_bound": planned_delay_lb,
        "evaluation": result,
        "dispatch_strategy": best_name,
        "run_trains": result.get("run_trains"),
        "missed_connections": result.get("missed_connections"),
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/railway_disruption_recovery_solution.json"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = solve(args.env_dir, args.output)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

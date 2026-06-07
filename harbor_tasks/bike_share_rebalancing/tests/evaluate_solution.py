#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "bike_share_rebalancing"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-8


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def to_bool(value: str | int | float | None) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    depots = {row["depot_id"]: row for row in read_csv(data_dir / "depots.csv")}
    vehicles = {row["vehicle_id"]: row for row in read_csv(data_dir / "vehicles.csv")}
    stations = {row["station_id"]: row for row in read_csv(data_dir / "stations.csv")}
    neighborhoods = {
        row["neighborhood"]: row for row in read_csv(data_dir / "neighborhood_targets.csv")
    }
    curbside_conflicts = read_csv(data_dir / "curbside_conflicts.csv")
    conflict_groups: dict[str, list[str]] = defaultdict(list)
    station_conflicts: dict[str, list[str]] = defaultdict(list)
    for row in curbside_conflicts:
        conflict_groups[row["conflict_group"]].append(row["station_id"])
        station_conflicts[row["station_id"]].append(row["conflict_group"])

    coords: dict[str, tuple[float, float]] = {}
    for depot_id, row in depots.items():
        coords[depot_id] = (f(row, "x_coord"), f(row, "y_coord"))
    for station_id, row in stations.items():
        coords[station_id] = (f(row, "x_coord"), f(row, "y_coord"))
    return {
        "config": config,
        "depots": depots,
        "vehicles": vehicles,
        "stations": stations,
        "neighborhoods": neighborhoods,
        "conflict_groups": dict(conflict_groups),
        "station_conflicts": dict(station_conflicts),
        "coords": coords,
    }


def travel_minutes(origin: str, destination: str, data: dict[str, Any]) -> int:
    ox, oy = data["coords"][origin]
    dx, dy = data["coords"][destination]
    params = data["config"]["travel_formula"]
    return int(
        math.ceil(
            float(params["base_travel_minutes"])
            + float(params["manhattan_minutes_per_grid"])
            * (abs(ox - dx) + abs(oy - dy))
        )
    )


def service_minutes(station: dict[str, str], classic_delta: float, ebike_delta: float) -> float:
    return (
        f(station, "service_fixed_minutes")
        + f(station, "service_minutes_per_classic") * abs(classic_delta)
        + f(station, "service_minutes_per_ebike") * abs(ebike_delta)
    )


def intervals_overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return min(a_end, b_end) - max(a_start, b_start) > EPS


def parse_solution(solution_path: Path) -> tuple[list[dict[str, str]], list[str]]:
    required = [
        "vehicle_id",
        "stop_sequence",
        "station_id",
        "arrival_minute",
        "departure_minute",
        "classic_delta",
        "ebike_delta",
    ]
    rows: list[dict[str, str]] = []
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return rows, [f"Solution columns must be exactly {required}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in required):
                continue
            cleaned = {col: (row.get(col) or "").strip() for col in required}
            cleaned["_line_no"] = str(line_no)
            rows.append(cleaned)
    return rows, []


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    depots = data["depots"]
    vehicles = data["vehicles"]
    stations = data["stations"]
    neighborhoods = data["neighborhoods"]
    station_conflicts = data["station_conflicts"]
    rows, errors = parse_solution(solution_path)
    objective_terms: dict[str, float] = defaultdict(float)

    by_vehicle: dict[str, list[dict[str, Any]]] = defaultdict(list)
    station_events: dict[str, list[dict[str, Any]]] = defaultdict(list)
    station_visit_counts: dict[str, int] = defaultdict(int)
    conflict_intervals: dict[str, list[dict[str, Any]]] = defaultdict(list)
    station_final = {
        sid: {
            "classic": f(row, "initial_classic_bikes"),
            "ebike": f(row, "initial_ebikes"),
        }
        for sid, row in stations.items()
    }
    depot_net_delta: dict[str, dict[str, float]] = defaultdict(lambda: {"classic": 0.0, "ebike": 0.0})

    for row in rows:
        vehicle_id = row["vehicle_id"]
        station_id = row["station_id"]
        if vehicle_id not in vehicles:
            errors.append(f"Line {row['_line_no']}: unknown vehicle_id {vehicle_id}")
            continue
        if station_id not in stations:
            errors.append(f"Line {row['_line_no']}: unknown station_id {station_id}")
            continue
        try:
            seq = int(row["stop_sequence"])
            arrival = float(row["arrival_minute"])
            departure = float(row["departure_minute"])
            classic_delta = float(row["classic_delta"])
            ebike_delta = float(row["ebike_delta"])
        except ValueError:
            errors.append(f"Line {row['_line_no']}: sequence, times, and deltas must be numeric")
            continue
        if seq <= 0:
            errors.append(f"Line {row['_line_no']}: stop_sequence must be positive")
        if abs(classic_delta - round(classic_delta)) > EPS:
            errors.append(f"Line {row['_line_no']}: classic_delta must be an integer")
        if abs(ebike_delta - round(ebike_delta)) > EPS:
            errors.append(f"Line {row['_line_no']}: ebike_delta must be an integer")
        if abs(classic_delta) <= EPS and abs(ebike_delta) <= EPS:
            errors.append(f"Line {row['_line_no']}: at least one delta must be nonzero")
        by_vehicle[vehicle_id].append(
            {
                "vehicle_id": vehicle_id,
                "station_id": station_id,
                "sequence": seq,
                "arrival": arrival,
                "departure": departure,
                "classic_delta": classic_delta,
                "ebike_delta": ebike_delta,
                "line_no": row["_line_no"],
            }
        )

    for depot_id in depots:
        initial_classic = sum(
            f(vehicle, "initial_classic_load")
            for vehicle in vehicles.values()
            if vehicle["depot_id"] == depot_id
        )
        initial_ebikes = sum(
            f(vehicle, "initial_ebike_load")
            for vehicle in vehicles.values()
            if vehicle["depot_id"] == depot_id
        )
        if initial_classic > f(depots[depot_id], "starting_classic_bikes") + EPS:
            errors.append(f"Depot {depot_id}: initial classic loads exceed starting stock")
        if initial_ebikes > f(depots[depot_id], "starting_ebikes") + EPS:
            errors.append(f"Depot {depot_id}: initial e-bike loads exceed starting stock")

    for vehicle_id, route in by_vehicle.items():
        vehicle = vehicles[vehicle_id]
        depot_id = vehicle["depot_id"]
        if depot_id not in depots:
            errors.append(f"{vehicle_id}: unknown depot_id {depot_id}")
            continue
        route.sort(key=lambda item: item["sequence"])
        expected = list(range(1, len(route) + 1))
        actual = [item["sequence"] for item in route]
        if actual != expected:
            errors.append(f"{vehicle_id}: stop_sequence values must be contiguous from 1; got {actual}")
        if len(route) > i(vehicle, "max_station_stops"):
            errors.append(f"{vehicle_id}: too many station stops {len(route)} > {i(vehicle, 'max_station_stops')}")

        objective_terms["dispatch"] += f(vehicle, "fixed_dispatch_cost")
        current = depot_id
        prev_depart = f(vehicle, "shift_start_minute")
        load_classic = f(vehicle, "initial_classic_load")
        load_ebike = f(vehicle, "initial_ebike_load")
        capacity = f(vehicle, "capacity_bikes")
        ebike_capacity = f(vehicle, "ebike_capacity")
        for stop in route:
            station_id = stop["station_id"]
            station = stations[station_id]
            arrival = stop["arrival"]
            departure = stop["departure"]
            classic_delta = stop["classic_delta"]
            ebike_delta = stop["ebike_delta"]
            travel = travel_minutes(current, station_id, data)
            objective_terms["travel"] += travel * f(vehicle, "travel_cost_per_minute")
            if arrival + EPS < prev_depart + travel:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: arrives at {station_id} before travel time allows")
            if arrival < f(station, "curbside_start_minute") - EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: arrives before {station_id} curbside window")
            if departure > f(station, "curbside_end_minute") + EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: departs after {station_id} curbside window")
            required_service = service_minutes(station, classic_delta, ebike_delta)
            if departure + EPS < arrival + required_service:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: departure does not allow required service time")
            objective_terms["handling"] += required_service * float(config["scoring"]["handling_cost_per_minute"])

            for bike_type, delta, column in [
                ("classic", classic_delta, "allowed_classic_direction"),
                ("ebike", ebike_delta, "allowed_ebike_direction"),
            ]:
                allowed = station[column].strip().lower()
                if allowed == "delivery" and delta < -EPS:
                    errors.append(f"{vehicle_id} stop {stop['sequence']}: {station_id} only allows {bike_type} deliveries")
                if allowed == "pickup" and delta > EPS:
                    errors.append(f"{vehicle_id} stop {stop['sequence']}: {station_id} only allows {bike_type} pickups")

            if abs(classic_delta) + abs(ebike_delta) + EPS < f(station, "min_transfer_if_visited"):
                errors.append(f"{vehicle_id} stop {stop['sequence']}: transfer at {station_id} is below minimum")
            if to_bool(station["first_wave_delivery_required"]) and (classic_delta > EPS or ebike_delta > EPS):
                if departure > f(station, "first_wave_end_minute") + EPS:
                    errors.append(f"{vehicle_id} stop {stop['sequence']}: late first-wave delivery to {station_id}")

            load_classic -= classic_delta
            load_ebike -= ebike_delta
            if load_classic < -EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: classic load is negative")
            if load_ebike < -EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: e-bike load is negative")
            if load_classic + load_ebike > capacity + EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: total truck load exceeds capacity")
            if load_ebike > ebike_capacity + EPS:
                errors.append(f"{vehicle_id} stop {stop['sequence']}: e-bike load exceeds rack capacity")

            station_visit_counts[station_id] += 1
            event = {
                "arrival": arrival,
                "departure": departure,
                "classic_delta": classic_delta,
                "ebike_delta": ebike_delta,
                "vehicle_id": vehicle_id,
                "sequence": stop["sequence"],
                "station_id": station_id,
            }
            station_events[station_id].append(event)
            for group in station_conflicts.get(station_id, []):
                conflict_intervals[group].append(event)
            depot_net_delta[depot_id]["classic"] += classic_delta
            depot_net_delta[depot_id]["ebike"] += ebike_delta
            current = station_id
            prev_depart = departure

        return_travel = travel_minutes(current, depot_id, data)
        objective_terms["travel"] += return_travel * f(vehicle, "travel_cost_per_minute")
        if prev_depart + return_travel > f(vehicle, "shift_end_minute") + EPS:
            errors.append(f"{vehicle_id}: route cannot return to {depot_id} before shift end")

    for station_id, count in station_visit_counts.items():
        if count > i(stations[station_id], "max_visits"):
            errors.append(f"{station_id}: visited {count} times, above max_visits")

    for station_id, events in station_events.items():
        station = stations[station_id]
        classic = f(station, "initial_classic_bikes")
        ebike = f(station, "initial_ebikes")
        for event in sorted(events, key=lambda item: item["departure"]):
            classic += event["classic_delta"]
            ebike += event["ebike_delta"]
            if classic < -EPS:
                errors.append(f"{station_id}: classic inventory negative after {event['vehicle_id']} stop {event['sequence']}")
            if ebike < -EPS:
                errors.append(f"{station_id}: e-bike inventory negative after {event['vehicle_id']} stop {event['sequence']}")
            if classic + ebike > f(station, "dock_capacity") + EPS:
                errors.append(f"{station_id}: combined inventory exceeds dock capacity after {event['vehicle_id']} stop {event['sequence']}")
        station_final[station_id] = {"classic": classic, "ebike": ebike}

    for station_id, station in stations.items():
        if to_bool(station["first_wave_delivery_required"]):
            classic = f(station, "initial_classic_bikes")
            ebike = f(station, "initial_ebikes")
            deadline = f(station, "first_wave_end_minute")
            for event in sorted(station_events.get(station_id, []), key=lambda item: item["departure"]):
                if event["departure"] <= deadline + EPS:
                    classic += event["classic_delta"]
                    ebike += event["ebike_delta"]
            if classic < f(station, "early_classic_min") - EPS:
                errors.append(f"{station_id}: first-wave classic inventory below early minimum")
            if ebike < f(station, "early_ebike_min") - EPS:
                errors.append(f"{station_id}: first-wave e-bike inventory below early minimum")

    for group, intervals in conflict_intervals.items():
        ordered = sorted(intervals, key=lambda item: item["arrival"])
        for left_idx, left in enumerate(ordered):
            for right in ordered[left_idx + 1:]:
                if not intervals_overlap(left["arrival"], left["departure"], right["arrival"], right["departure"]):
                    continue
                errors.append(
                    f"Curbside conflict {group}: {left['vehicle_id']} stop {left['sequence']} "
                    f"overlaps {right['vehicle_id']} stop {right['sequence']}"
                )

    scoring = config["scoring"]
    for station_id, station in stations.items():
        final = station_final[station_id]
        classic_shortage = max(0.0, f(station, "target_classic_min") - final["classic"])
        classic_surplus = max(0.0, final["classic"] - f(station, "target_classic_max"))
        ebike_shortage = max(0.0, f(station, "target_ebike_min") - final["ebike"])
        ebike_surplus = max(0.0, final["ebike"] - f(station, "target_ebike_max"))
        objective_terms["classic_shortage"] += (
            f(station, "priority_classic")
            * float(scoring["classic_shortage_penalty_per_bike"])
            * classic_shortage
        )
        objective_terms["classic_surplus"] += (
            f(station, "priority_classic")
            * float(scoring["classic_surplus_penalty_per_bike"])
            * classic_surplus
        )
        objective_terms["ebike_shortage"] += (
            f(station, "priority_ebike")
            * float(scoring["ebike_shortage_penalty_per_bike"])
            * ebike_shortage
        )
        objective_terms["ebike_surplus"] += (
            f(station, "priority_ebike")
            * float(scoring["ebike_surplus_penalty_per_bike"])
            * ebike_surplus
        )

    for depot_id, depot in depots.items():
        final_classic = f(depot, "starting_classic_bikes") - depot_net_delta[depot_id]["classic"]
        final_ebikes = f(depot, "starting_ebikes") - depot_net_delta[depot_id]["ebike"]
        if final_classic < f(depot, "ending_classic_min") - EPS:
            errors.append(f"{depot_id}: final classic stock {final_classic:.3f} below ending minimum")
        if final_ebikes < f(depot, "ending_ebikes_min") - EPS:
            errors.append(f"{depot_id}: final e-bike stock {final_ebikes:.3f} below ending minimum")

    for neighborhood, rule in neighborhoods.items():
        members = [sid for sid, station in stations.items() if station["neighborhood"] == neighborhood]
        total_classic = sum(station_final[sid]["classic"] for sid in members)
        total_ebikes = sum(station_final[sid]["ebike"] for sid in members)
        if total_classic < f(rule, "min_total_classic") - EPS:
            errors.append(f"{neighborhood}: final classic inventory {total_classic:.3f} below neighborhood minimum")
        if total_classic > f(rule, "max_total_classic") + EPS:
            errors.append(f"{neighborhood}: final classic inventory {total_classic:.3f} above neighborhood maximum")
        if total_ebikes < f(rule, "min_total_ebikes") - EPS:
            errors.append(f"{neighborhood}: final e-bike inventory {total_ebikes:.3f} below neighborhood minimum")
        if total_ebikes > f(rule, "max_total_ebikes") + EPS:
            errors.append(f"{neighborhood}: final e-bike inventory {total_ebikes:.3f} above neighborhood maximum")

    feasible = not errors
    score = round(sum(objective_terms.values()), 6) if feasible else None
    summary = {
        "feasible": feasible,
        "score": score,
        "errors": errors[:200],
        "error_count": len(errors),
        "used_vehicles": len(by_vehicle),
        "total_stops": sum(len(route) for route in by_vehicle.values()),
        "station_final_inventory": {
            sid: {
                "classic": round(value["classic"], 6),
                "ebike": round(value["ebike"], 6),
            }
            for sid, value in sorted(station_final.items())
        },
        "objective_terms": {key: round(value, 6) for key, value in sorted(objective_terms.items())},
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    result = validate_and_score(args.solution, args.env_dir)
    if args.summary_only:
        compact = {key: value for key, value in result.items() if key != "errors"}
        if result["errors"]:
            compact["first_errors"] = result["errors"][:10]
        print(json.dumps(compact, indent=2, sort_keys=True))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["feasible"] else 1)


if __name__ == "__main__":
    main()

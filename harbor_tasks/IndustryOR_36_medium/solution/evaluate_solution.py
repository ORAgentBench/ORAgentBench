#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path


ENV_NAME = "IndustryOR_36_medium"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = [
    "vehicle_id",
    "stop_sequence",
    "customer_id",
    "appointment_id",
    "arrival_time",
    "service_start_time",
    "departure_time",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def keyed(rows: list[dict[str, str]], key: str, table_name: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row[key]
        if value in result:
            raise ValueError(f"{table_name}: duplicate key {value}")
        result[value] = row
    return result


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def b(row: dict[str, str], key: str) -> bool:
    return str(row[key]).strip() in {"1", "true", "True", "yes", "YES"}


def dist(a: dict[str, float] | dict[str, str], b_row: dict[str, float] | dict[str, str]) -> float:
    return math.hypot(float(a["x"]) - float(b_row["x"]), float(a["y"]) - float(b_row["y"]))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    vehicles = keyed(read_csv(data_dir / "vehicles.csv"), "vehicle_id", "vehicles.csv")
    customers = keyed(read_csv(data_dir / "customers.csv"), "customer_id", "customers.csv")
    access = {
        (row["vehicle_type"], row["zone"]): b(row, "allowed")
        for row in read_csv(data_dir / "vehicle_zone_access.csv")
    }
    appointments = read_csv(data_dir / "appointment_options.csv")
    appointment_by_id = keyed(appointments, "appointment_id", "appointment_options.csv")
    appts_by_customer: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in appointments:
        appts_by_customer[row["customer_id"]].append(row)
    dock_capacity = {
        (row["dock_id"], row["capacity_group"]): int(row["max_service_starts"])
        for row in read_csv(data_dir / "dock_capacity.csv")
    }
    distance_limits = {
        row["vehicle_id"]: float(row["max_route_distance"])
        for row in read_csv(data_dir / "vehicle_distance_limits.csv")
    }
    traffic_periods = read_csv(data_dir / "traffic_periods.csv")
    traffic_rules = read_csv(data_dir / "traffic_time_rules.csv")
    driver_break_rules = read_csv(data_dir / "driver_break_rules.csv")
    vehicle_stop_limits = {
        row["vehicle_type"]: int(row["max_customer_stops"])
        for row in read_csv(data_dir / "vehicle_stop_limits.csv")
    }
    return {
        "config": config,
        "depot": config["depot"],
        "vehicles": vehicles,
        "customers": customers,
        "access": access,
        "appointment_by_id": appointment_by_id,
        "appts_by_customer": appts_by_customer,
        "dock_capacity": dock_capacity,
        "distance_limits": distance_limits,
        "traffic_periods": traffic_periods,
        "traffic_rules": traffic_rules,
        "driver_break_rules": driver_break_rules,
        "vehicle_stop_limits": vehicle_stop_limits,
        "escort_rules": read_csv(data_dir / "escort_rules.csv"),
        "route_pair_conflicts": read_csv(data_dir / "route_pair_conflicts.csv"),
    }


def close(a: float, b_value: float, tol: float) -> bool:
    return abs(a - b_value) <= tol


def node_zone(data: dict, node: dict[str, str] | dict[str, float], is_depot: bool = False) -> str:
    if is_depot:
        return "DEPOT"
    return str(node["zone"])


def period_for_time(data: dict, departure_time: float) -> dict[str, str] | None:
    for period in data["traffic_periods"]:
        start = f(period, "start_minute")
        end = f(period, "end_minute")
        if start <= departure_time < end or close(departure_time, end, 1e-9):
            return period
    return None


def rule_specificity(rule: dict[str, str], from_zone: str, to_zone: str, vehicle_type: str) -> int | None:
    score = 0
    for key, value in (("from_zone", from_zone), ("to_zone", to_zone), ("vehicle_type", vehicle_type)):
        rule_value = rule[key]
        if rule_value == value:
            score += 1
        elif rule_value != "ALL":
            return None
    return score


def traffic_rule(data: dict, from_zone: str, to_zone: str, vehicle_type: str, departure_time: float) -> dict[str, str] | None:
    period = period_for_time(data, departure_time)
    if period is None:
        return None
    best: tuple[int, dict[str, str]] | None = None
    for rule in data["traffic_rules"]:
        if rule["period_id"] != period["period_id"]:
            continue
        score = rule_specificity(rule, from_zone, to_zone, vehicle_type)
        if score is None:
            continue
        if best is None or score > best[0]:
            best = (score, rule)
    return best[1] if best else None


def traffic_travel_time(
    data: dict,
    from_node: dict[str, str] | dict[str, float],
    to_node: dict[str, str] | dict[str, float],
    vehicle_type: str,
    departure_time: float,
    from_is_depot: bool = False,
    to_is_depot: bool = False,
) -> tuple[float, str | None]:
    from_zone = node_zone(data, from_node, from_is_depot)
    to_zone = node_zone(data, to_node, to_is_depot)
    rule = traffic_rule(data, from_zone, to_zone, vehicle_type, departure_time)
    if rule is not None and not b(rule, "allowed"):
        return math.inf, f"{rule['period_id']} forbids {from_zone}->{to_zone} for {vehicle_type}"
    multiplier = f(rule, "travel_time_multiplier") if rule is not None else 1.0
    return dist(from_node, to_node) * multiplier, None


def parse_solution(path: Path) -> tuple[list[dict], list[str]]:
    errors: list[str] = []
    rows: list[dict] = []
    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return [], [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            parsed = {key: row[key].strip() for key in SOLUTION_COLUMNS[:4]}
            try:
                parsed["stop_sequence"] = int(parsed["stop_sequence"])
                parsed["arrival_time"] = float(row["arrival_time"])
                parsed["service_start_time"] = float(row["service_start_time"])
                parsed["departure_time"] = float(row["departure_time"])
            except ValueError:
                errors.append(f"Line {line_no}: stop_sequence and times must be numeric")
                continue
            parsed["line_no"] = line_no
            rows.append(parsed)
    return rows, errors


def route_distance(data: dict, stops: list[dict]) -> float:
    if not stops:
        return 0.0
    customers = data["customers"]
    total = dist(data["depot"], customers[stops[0]["customer_id"]])
    for prev, cur in zip(stops, stops[1:]):
        total += dist(customers[prev["customer_id"]], customers[cur["customer_id"]])
    total += dist(customers[stops[-1]["customer_id"]], data["depot"])
    return total


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    time_tol = float(data["config"]["time_tolerance"])
    rows, errors = parse_solution(solution_path)
    vehicles = data["vehicles"]
    customers = data["customers"]
    appointment_by_id = data["appointment_by_id"]

    by_vehicle: dict[str, list[dict]] = defaultdict(list)
    customer_seen: Counter[str] = Counter()
    dock_counts: Counter[tuple[str, str]] = Counter()
    service_start_by_customer: dict[str, float] = {}
    vehicle_by_customer: dict[str, str] = {}

    for row in rows:
        vehicle_id = row["vehicle_id"]
        customer_id = row["customer_id"]
        appointment_id = row["appointment_id"]
        if vehicle_id not in vehicles:
            errors.append(f"Line {row['line_no']}: unknown vehicle {vehicle_id}")
            continue
        if customer_id not in customers:
            errors.append(f"Line {row['line_no']}: unknown customer {customer_id}")
            continue
        if appointment_id not in appointment_by_id:
            errors.append(f"Line {row['line_no']}: unknown appointment {appointment_id}")
            continue
        appt = appointment_by_id[appointment_id]
        if appt["customer_id"] != customer_id:
            errors.append(f"Line {row['line_no']}: appointment {appointment_id} does not belong to {customer_id}")
        if row["stop_sequence"] <= 0:
            errors.append(f"Line {row['line_no']}: stop_sequence must be positive")
        if row["service_start_time"] + time_tol < row["arrival_time"]:
            errors.append(f"Line {row['line_no']}: service starts before arrival")
        if row["service_start_time"] + time_tol < f(appt, "window_start") or row["service_start_time"] - time_tol > f(appt, "window_end"):
            errors.append(f"{customer_id}: service start {row['service_start_time']} is outside appointment {appointment_id}")
        expected_departure = row["service_start_time"] + f(customers[customer_id], "service_minutes")
        if not close(row["departure_time"], expected_departure, time_tol):
            errors.append(f"{customer_id}: departure must equal service start plus service duration")
        vehicle_type = vehicles[vehicle_id]["vehicle_type"]
        zone = customers[customer_id]["zone"]
        if not data["access"].get((vehicle_type, zone), False):
            errors.append(f"{vehicle_id}/{customer_id}: vehicle type {vehicle_type} is not allowed in zone {zone}")
        by_vehicle[vehicle_id].append(row)
        customer_seen[customer_id] += 1
        service_start_by_customer[customer_id] = row["service_start_time"]
        vehicle_by_customer[customer_id] = vehicle_id
        dock_counts[(appt["dock_id"], appt["capacity_group"])] += 1

    for customer_id in customers:
        if customer_seen[customer_id] != 1:
            errors.append(f"{customer_id}: appears {customer_seen[customer_id]} times; expected exactly once")

    for key, count in dock_counts.items():
        limit = data["dock_capacity"].get(key)
        if limit is None:
            errors.append(f"Dock capacity group {key} is not listed")
        elif count > limit:
            errors.append(f"Dock capacity {key} has {count} starts; limit is {limit}")

    total_distance = 0.0
    used_vehicles = 0
    for vehicle_id, stops in by_vehicle.items():
        stops.sort(key=lambda item: item["stop_sequence"])
        seqs = [row["stop_sequence"] for row in stops]
        if seqs != list(range(1, len(seqs) + 1)):
            errors.append(f"{vehicle_id}: stop_sequence values must be contiguous from 1")
        vehicle_type = vehicles[vehicle_id]["vehicle_type"]
        max_stops = data["vehicle_stop_limits"].get(vehicle_type)
        if max_stops is not None and len(stops) > max_stops:
            errors.append(f"{vehicle_id}: {len(stops)} stops exceed {vehicle_type} curb permit limit {max_stops}")
        initial_load = sum(f(customers[row["customer_id"]], "demand_units") for row in stops)
        capacity = f(vehicles[vehicle_id], "capacity_units")
        if initial_load > capacity + tol:
            errors.append(f"{vehicle_id}: departure delivery load {initial_load} exceeds capacity {vehicles[vehicle_id]['capacity_units']}")
        if stops:
            used_vehicles += 1
            distance_value = route_distance(data, stops)
            total_distance += distance_value
            max_distance = data["distance_limits"].get(vehicle_id)
            if max_distance is None:
                errors.append(f"{vehicle_id}: missing vehicle distance limit")
            elif distance_value > max_distance + tol:
                errors.append(f"{vehicle_id}: route distance {distance_value} exceeds max_route_distance {max_distance}")
        current = dict(data["depot"])
        current_departure = f(vehicles[vehicle_id], "shift_start")
        route_start = current_departure
        onboard = initial_load
        wait_breaks: list[tuple[str, float, float]] = []
        for row in stops:
            customer = customers[row["customer_id"]]
            travel_time, traffic_error = traffic_travel_time(
                data,
                current,
                customer,
                vehicles[vehicle_id]["vehicle_type"],
                current_departure,
                from_is_depot=current == data["depot"],
            )
            if traffic_error:
                errors.append(f"{vehicle_id}/{row['customer_id']}: traffic rule {traffic_error} at departure {current_departure}")
                min_arrival = math.inf
            else:
                min_arrival = current_departure + travel_time
            if row["arrival_time"] + time_tol < min_arrival:
                errors.append(f"{vehicle_id}/{row['customer_id']}: arrival is earlier than route travel allows")
            wait_time = row["service_start_time"] - row["arrival_time"]
            if wait_time >= 0:
                wait_breaks.append((row["customer_id"], row["arrival_time"], wait_time))
            if onboard + tol < f(customer, "demand_units"):
                errors.append(f"{vehicle_id}/{row['customer_id']}: onboard delivery load is below this stop's delivery demand")
            onboard = onboard - f(customer, "demand_units") + f(customer, "pickup_units")
            if onboard > capacity + tol:
                errors.append(f"{vehicle_id}/{row['customer_id']}: onboard load after service {onboard} exceeds vehicle capacity {capacity}")
            if onboard < -tol:
                errors.append(f"{vehicle_id}/{row['customer_id']}: onboard load after service is negative")
            current = customer
            current_departure = row["departure_time"]
        if stops:
            return_travel, traffic_error = traffic_travel_time(
                data,
                current,
                data["depot"],
                vehicles[vehicle_id]["vehicle_type"],
                current_departure,
                to_is_depot=True,
            )
            if traffic_error:
                errors.append(f"{vehicle_id}: traffic rule {traffic_error} on return at departure {current_departure}")
                return_time = math.inf
            else:
                return_time = current_departure + return_travel
            if return_time > f(vehicles[vehicle_id], "shift_end") + time_tol:
                errors.append(f"{vehicle_id}: returns at {return_time}, after shift end {vehicles[vehicle_id]['shift_end']}")
            if return_time - route_start > f(vehicles[vehicle_id], "max_route_minutes") + time_tol:
                errors.append(f"{vehicle_id}: route duration {return_time - route_start} exceeds max_route_minutes")
            for rule in data["driver_break_rules"]:
                route_duration = return_time - route_start
                if route_duration <= f(rule, "min_route_duration_minutes") + time_tol:
                    continue
                break_ok = False
                for customer_id, arrival_time, wait_time in wait_breaks:
                    if (
                        wait_time + time_tol >= f(rule, "required_break_minutes")
                        and arrival_time - route_start <= f(rule, "max_continuous_duty_minutes") + time_tol
                        and b(rule, "break_can_be_customer_wait")
                    ):
                        break_ok = True
                        break
                if not break_ok:
                    errors.append(
                        f"{vehicle_id}: route duration {route_duration} requires a {rule['required_break_minutes']}-minute break "
                        f"before {rule['max_continuous_duty_minutes']} minutes of continuous duty"
                    )

    for rule in data["escort_rules"]:
        first = rule["first_customer_id"]
        second = rule["second_customer_id"]
        if first in vehicle_by_customer and second in vehicle_by_customer:
            if b(rule, "same_vehicle_required") and vehicle_by_customer[first] != vehicle_by_customer[second]:
                errors.append(f"{rule['rule_id']}: {first} and {second} must use the same vehicle")
            if service_start_by_customer[first] > service_start_by_customer[second] + time_tol:
                errors.append(f"{rule['rule_id']}: {first} must be served before {second}")
            gap = service_start_by_customer[second] - service_start_by_customer[first]
            if gap > f(rule, "max_start_gap_minutes") + time_tol:
                errors.append(f"{rule['rule_id']}: start gap {gap} exceeds max_start_gap_minutes")

    for row in data["route_pair_conflicts"]:
        a = row["customer_id"]
        b_customer = row["conflict_customer_id"]
        if a in vehicle_by_customer and b_customer in vehicle_by_customer and vehicle_by_customer[a] == vehicle_by_customer[b_customer]:
            errors.append(f"{a}/{b_customer}: route conflict pair appears on {vehicle_by_customer[a]}")

    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": total_distance if feasible else None,
        "total_distance": total_distance if feasible else None,
        "used_vehicles": used_vehicles,
        "objective_sense": "minimize",
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate IndustryOR_36_medium CBD routing solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = evaluate(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

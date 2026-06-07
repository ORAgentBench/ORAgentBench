#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "fuel_tanker_compartment_routing"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6
GROUP_RANK = {"M": 0, "R": 1, "F": 2}
VEHICLE_CLASS_RANK = {"S": 1, "M": 2, "H": 3}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fobj:
        return list(csv.DictReader(fobj))


def to_float(value: Any, label: str, errors: list[str]) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be numeric")
        return 0.0
    if not math.isfinite(number):
        errors.append(f"{label} must be finite")
        return 0.0
    return number


def to_int(value: Any, label: str, errors: list[str]) -> int:
    try:
        number = int(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be an integer")
        return 0
    return number


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    products = {row["product_id"]: row for row in read_csv(data_dir / "products.csv")}
    vehicles = {row["vehicle_id"]: row for row in read_csv(data_dir / "vehicles.csv")}
    compartments: dict[str, dict[str, dict[str, str]]] = defaultdict(dict)
    for row in read_csv(data_dir / "compartments.csv"):
        compartments[row["vehicle_id"]][row["compartment_id"]] = row
    stations = {row["station_id"]: row for row in read_csv(data_dir / "stations.csv")}
    orders = {row["order_id"]: row for row in read_csv(data_dir / "orders.csv")}
    loading_slots = {int(row["start_min"]): row for row in read_csv(data_dir / "loading_slots.csv")}
    loading_bays = {row["bay_id"]: row for row in read_csv(data_dir / "loading_bays.csv")}
    cleaning_rules = {
        (row["from_hose_family"], row["to_hose_family"]): row
        for row in read_csv(data_dir / "terminal_cleaning_rules.csv")
    }
    rest_stops = {row["node_id"]: row for row in read_csv(data_dir / "rest_stops.csv")}
    risk_zones = {
        (row["from_zone"], row["to_zone"]): row for row in read_csv(data_dir / "risk_zones.csv")
    }
    adjustments: dict[frozenset[str], dict[str, str]] = {}
    for row in read_csv(data_dir / "road_adjustments.csv"):
        adjustments[frozenset((row["from_node"], row["to_node"]))] = row
    product_rules = read_csv(data_dir / "station_product_rules.csv")
    exceptions = {
        (row["vehicle_id"], row["station_id"]): row["rule"]
        for row in read_csv(data_dir / "vehicle_station_exceptions.csv")
    }
    return {
        "config": config,
        "products": products,
        "vehicles": vehicles,
        "compartments": dict(compartments),
        "stations": stations,
        "orders": orders,
        "loading_slots": loading_slots,
        "loading_bays": loading_bays,
        "cleaning_rules": cleaning_rules,
        "rest_stops": rest_stops,
        "risk_zones": risk_zones,
        "adjustments": adjustments,
        "product_rules": product_rules,
        "exceptions": exceptions,
    }


def node_record(data: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    cfg = data["config"]
    if node_id == cfg["depot_id"]:
        return {
            "lat": cfg["terminal_lat"],
            "lon": cfg["terminal_lon"],
            "risk_zone": "industrial",
            "node_type": "depot",
        }
    if node_id in data["stations"]:
        row = data["stations"][node_id].copy()
        row["node_type"] = "station"
        return row
    if node_id in data["rest_stops"]:
        row = data["rest_stops"][node_id].copy()
        row["node_type"] = "rest"
        return row
    return None


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    radius = 6371.0088
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * radius * math.asin(math.sqrt(a))


def travel(data: dict[str, Any], a: str, b: str) -> tuple[float, float, float]:
    if a == b:
        return 0.0, 0.0, 0.0
    rec_a = node_record(data, a)
    rec_b = node_record(data, b)
    if rec_a is None or rec_b is None:
        return float("inf"), float("inf"), float("inf")
    base_km = 1.23 * haversine_km(float(rec_a["lat"]), float(rec_a["lon"]), float(rec_b["lat"]), float(rec_b["lon"]))
    adjustment = data["adjustments"].get(frozenset((a, b)))
    extra_km = float(adjustment["extra_km"]) if adjustment else 0.0
    extra_min = float(adjustment["extra_minutes"]) if adjustment else 0.0
    road_km = base_km + extra_km
    risk = data["risk_zones"].get((rec_a["risk_zone"], rec_b["risk_zone"]))
    if risk is None:
        risk = data["risk_zones"].get((rec_b["risk_zone"], rec_a["risk_zone"]))
    time_factor = float(risk["time_factor"]) if risk else 1.12
    surcharge_factor = float(risk["hazmat_surcharge_factor"]) if risk else 1.0
    minutes = road_km / float(data["config"]["base_speed_kmph"]) * 60.0 * time_factor + extra_min
    surcharge = road_km * surcharge_factor * float(data["config"]["hazmat_surcharge_per_km"])
    return minutes, road_km, surcharge


def allowed_vehicle_at_station(data: dict[str, Any], vehicle_id: str, station_id: str) -> bool:
    exception = data["exceptions"].get((vehicle_id, station_id))
    if exception == "allowed":
        return True
    if exception == "blocked":
        return False
    allowed = set(data["vehicles"][vehicle_id]["allowed_station_classes"].split("|"))
    return data["stations"][station_id]["access_class"] in allowed


def parse_solution(solution_path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        payload = json.loads(solution_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, ["solution file not found"]
    except json.JSONDecodeError as exc:
        return None, [f"solution.json is not valid JSON: {exc}"]
    if not isinstance(payload, dict):
        return None, ["solution root must be a JSON object"]
    if not isinstance(payload.get("trips"), list):
        return None, ["solution must contain a list field named trips"]
    return payload, []


def cleaning_requirement(data: dict[str, Any], previous: set[str], current: set[str]) -> tuple[float, float]:
    cleanout_min = 0.0
    cleanout_cost = 0.0
    for source in previous:
        for target in current:
            rule = data["cleaning_rules"].get((source, target))
            if rule is None:
                cleanout_min = max(cleanout_min, 30.0)
                cleanout_cost = max(cleanout_cost, 95.0)
                continue
            cleanout_min = max(cleanout_min, float(rule["cleanout_min"]))
            cleanout_cost = max(cleanout_cost, float(rule["cleanout_cost"]))
    return cleanout_min, cleanout_cost


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    cfg = data["config"]
    tol = float(cfg.get("feasibility_tolerance", 1e-6))
    errors: list[str] = []
    warnings: list[str] = []
    payload, parse_errors = parse_solution(solution_path)
    errors.extend(parse_errors)
    if payload is None:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": errors,
            "error_count": len(errors),
        }

    delivered: dict[str, dict[str, Any]] = {}
    station_service: dict[str, list[tuple[str, int]]] = defaultdict(list)
    slot_usage: Counter[int] = Counter()
    trip_ids: set[str] = set()
    vehicle_trips: dict[str, list[dict[str, Any]]] = defaultdict(list)
    total_distance = 0.0
    total_hazmat = 0.0
    total_late_penalty = 0.0
    total_shortfall_penalty = 0.0
    total_fixed = 0.0
    total_slot_cost = 0.0
    total_bay_cost = 0.0
    total_cleaning_cost = 0.0
    bay_slot_usage: Counter[tuple[int, str]] = Counter()
    bay_loads: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for trip_index, trip in enumerate(payload["trips"], start=1):
        label = f"Trip {trip_index}"
        if not isinstance(trip, dict):
            errors.append(f"{label}: each trip must be an object")
            continue
        vehicle_id = str(trip.get("vehicle_id", "")).strip()
        trip_id = str(trip.get("trip_id", "")).strip()
        if vehicle_id not in data["vehicles"]:
            errors.append(f"{label}: unknown vehicle_id {vehicle_id}")
            continue
        if not trip_id:
            errors.append(f"{label}: trip_id is required")
            trip_id = f"__missing_{trip_index}"
        if trip_id in trip_ids:
            errors.append(f"{label}: duplicate trip_id {trip_id}")
        trip_ids.add(trip_id)
        vehicle = data["vehicles"][vehicle_id]
        bay_id = str(trip.get("bay_id", "")).strip()
        bay = data["loading_bays"].get(bay_id)
        if bay is None:
            errors.append(f"{label}: bay_id must be one of the listed loading bays")
        else:
            total_bay_cost += float(bay["bay_cost"])
            if VEHICLE_CLASS_RANK[vehicle["vehicle_class"]] > VEHICLE_CLASS_RANK[bay["max_vehicle_class"]]:
                errors.append(f"{label}: vehicle class {vehicle['vehicle_class']} is too large for bay {bay_id}")
        load_start = to_float(trip.get("load_start_min"), f"{label}: load_start_min", errors)
        slot_key = int(round(load_start))
        if abs(load_start - slot_key) > tol or slot_key not in data["loading_slots"]:
            errors.append(f"{label}: load_start_min must match a listed loading slot start")
        else:
            slot_usage[slot_key] += 1
            total_slot_cost += float(data["loading_slots"][slot_key]["slot_cost"])
            if bay is not None:
                bay_slot_usage[slot_key, bay_id] += 1

        stops_raw = trip.get("stops")
        deliveries_raw = trip.get("deliveries")
        if not isinstance(stops_raw, list) or not stops_raw:
            errors.append(f"{label}: stops must be a non-empty list")
            continue
        if not isinstance(deliveries_raw, list) or not deliveries_raw:
            errors.append(f"{label}: deliveries must be a non-empty list")
            continue

        stops: list[dict[str, Any]] = []
        previous_node = cfg["depot_id"]
        previous_departure = load_start + float(cfg["loading_duration_min"])
        last_reset_departure = previous_departure
        trip_distance = 0.0
        trip_hazmat = 0.0
        station_stop_nodes: dict[int, str] = {}

        for stop_index, stop in enumerate(stops_raw, start=1):
            if not isinstance(stop, dict):
                errors.append(f"{label}: stop {stop_index} must be an object")
                continue
            node_id = str(stop.get("node_id", "")).strip()
            record = node_record(data, node_id)
            if record is None or node_id == cfg["depot_id"]:
                errors.append(f"{label}: stop {stop_index} has unknown or invalid node_id {node_id}")
                continue
            arrival = to_float(stop.get("arrival_min"), f"{label} stop {stop_index}: arrival_min", errors)
            departure = to_float(stop.get("departure_min"), f"{label} stop {stop_index}: departure_min", errors)
            if departure + tol < arrival:
                errors.append(f"{label} stop {stop_index}: departure before arrival")
            travel_min, km, surcharge = travel(data, previous_node, node_id)
            trip_distance += km
            trip_hazmat += surcharge
            if arrival + tol < previous_departure + travel_min:
                errors.append(f"{label} stop {stop_index}: arrival is earlier than travel permits from {previous_node}")

            if record["node_type"] == "station":
                station = data["stations"][node_id]
                if not allowed_vehicle_at_station(data, vehicle_id, node_id):
                    errors.append(f"{label} stop {stop_index}: vehicle {vehicle_id} is not allowed at station {node_id}")
                earliest = float(station["earliest_min"])
                preferred = float(station["preferred_latest_min"])
                latest = float(station["latest_min"])
                if arrival + tol < earliest or arrival - tol > latest:
                    errors.append(f"{label} stop {stop_index}: arrival outside hard delivery window for {node_id}")
                total_late_penalty += max(0.0, arrival - preferred) * float(cfg["late_penalty_per_min"])
                station_stop_nodes[stop_index] = node_id
            else:
                min_break = float(record["min_break_min"])
                if departure + tol < arrival + min_break:
                    errors.append(f"{label} stop {stop_index}: rest stop dwell is shorter than required break")
                if arrival - last_reset_departure > float(cfg["driver_break_after_min"]) + tol:
                    errors.append(f"{label} stop {stop_index}: rest stop occurs after the continuous-duty threshold")
                last_reset_departure = departure

            if record["node_type"] != "rest" and departure - last_reset_departure > float(cfg["driver_break_after_min"]) + tol:
                errors.append(f"{label} stop {stop_index}: continuous duty exceeds driver-break threshold")
            stops.append({"node_id": node_id, "arrival": arrival, "departure": departure, "type": record["node_type"]})
            previous_node = node_id
            previous_departure = departure

        return_min, return_km, return_surcharge = travel(data, previous_node, cfg["depot_id"])
        trip_distance += return_km
        trip_hazmat += return_surcharge
        return_time = previous_departure + return_min
        trip_elapsed = return_time - load_start
        if return_time - tol > float(cfg["shift_end_min"]):
            errors.append(f"{label}: returns after terminal shift end")
        if trip_elapsed - tol > float(cfg["max_trip_elapsed_min"]):
            errors.append(f"{label}: trip elapsed time exceeds max_trip_elapsed_min")
        total_distance += trip_distance
        total_hazmat += trip_hazmat
        total_fixed += float(vehicle["fixed_trip_cost"])

        comp_usage: dict[str, dict[str, Any]] = {}
        delivered_by_sequence: Counter[int] = Counter()
        hose_families: set[str] = set()
        for delivery_index, delivery in enumerate(deliveries_raw, start=1):
            if not isinstance(delivery, dict):
                errors.append(f"{label}: delivery {delivery_index} must be an object")
                continue
            order_id = str(delivery.get("order_id", "")).strip()
            compartment_id = str(delivery.get("compartment_id", "")).strip()
            sequence = to_int(delivery.get("stop_sequence"), f"{label} delivery {delivery_index}: stop_sequence", errors)
            quantity = to_float(delivery.get("quantity_liters"), f"{label} delivery {delivery_index}: quantity_liters", errors)
            if order_id not in data["orders"]:
                errors.append(f"{label} delivery {delivery_index}: unknown order_id {order_id}")
                continue
            if order_id in delivered:
                errors.append(f"{label} delivery {delivery_index}: duplicate delivery for order {order_id}")
                continue
            if sequence not in station_stop_nodes:
                errors.append(f"{label} delivery {delivery_index}: stop_sequence must refer to a station stop")
                continue
            order = data["orders"][order_id]
            if station_stop_nodes[sequence] != order["station_id"]:
                errors.append(f"{label} delivery {delivery_index}: order {order_id} is delivered at the wrong station")
                continue
            if compartment_id not in data["compartments"].get(vehicle_id, {}):
                errors.append(f"{label} delivery {delivery_index}: compartment {compartment_id} is not on {vehicle_id}")
                continue
            if compartment_id in comp_usage:
                errors.append(f"{label} delivery {delivery_index}: compartment {compartment_id} is used more than once")
                continue
            compartment = data["compartments"][vehicle_id][compartment_id]
            product_id = order["product_id"]
            hose_families.add(data["products"][product_id]["hose_family"])
            if product_id not in compartment["compatible_products"].split("|"):
                errors.append(f"{label} delivery {delivery_index}: compartment {compartment_id} is not compatible with {product_id}")
            if quantity - float(compartment["capacity_liters"]) > tol:
                errors.append(f"{label} delivery {delivery_index}: quantity exceeds compartment capacity")
            if quantity + tol < float(order["min_liters"]) or quantity - tol > float(order["demand_liters"]):
                errors.append(f"{label} delivery {delivery_index}: quantity outside allowed fill range for {order_id}")
            shortfall = max(0.0, float(order["demand_liters"]) - quantity)
            total_shortfall_penalty += shortfall * float(order["shortfall_penalty_per_liter"])
            delivered[order_id] = {
                "trip_id": trip_id,
                "vehicle_id": vehicle_id,
                "station_id": order["station_id"],
                "product_id": product_id,
                "sequence": sequence,
                "quantity": quantity,
                "compartment_id": compartment_id,
                "group": compartment["group"],
            }
            comp_usage[compartment_id] = delivered[order_id]
            station_service[order["station_id"]].append((trip_id, sequence))
            delivered_by_sequence[sequence] += 1

        station_service_minutes = defaultdict(float)
        for order_id, info in delivered.items():
            if info["trip_id"] != trip_id:
                continue
            station_service_minutes[info["sequence"]] += info["quantity"] / float(cfg["service_liters_per_min"])
        for sequence, station_id in station_stop_nodes.items():
            stop = stops[sequence - 1]
            required = float(data["stations"][station_id]["fixed_service_min"]) + station_service_minutes[sequence]
            if delivered_by_sequence[sequence] == 0:
                warnings.append(f"{label} stop {sequence}: station stop {station_id} has no delivery")
            if stop["departure"] + tol < stop["arrival"] + required:
                errors.append(f"{label} stop {sequence}: departure before station service can finish")

        group_sequences: dict[str, list[int]] = defaultdict(list)
        trip_volume = 0.0
        trip_weight = 0.0
        for info in comp_usage.values():
            group_sequences[info["group"]].append(info["sequence"])
            trip_volume += info["quantity"]
            trip_weight += info["quantity"] * float(data["products"][info["product_id"]]["density_kg_per_liter"])
        if trip_volume - float(vehicle["max_volume_liters"]) > tol:
            errors.append(f"{label}: trip volume exceeds vehicle max_volume_liters")
        if trip_weight - float(vehicle["max_payload_kg"]) > tol:
            errors.append(f"{label}: trip payload exceeds max_payload_kg")
        if group_sequences.get("M") and group_sequences.get("R"):
            if max(group_sequences["M"]) > min(group_sequences["R"]):
                errors.append(f"{label}: rear compartment unloads before all middle compartments are empty")
        if group_sequences.get("R") and group_sequences.get("F"):
            if max(group_sequences["R"]) > min(group_sequences["F"]):
                errors.append(f"{label}: front compartment unloads before all rear compartments are empty")
        if group_sequences.get("M") and group_sequences.get("F"):
            if max(group_sequences["M"]) > min(group_sequences["F"]):
                errors.append(f"{label}: front compartment unloads before all middle compartments are empty")
        if bay is not None:
            compatible_families = set(bay["compatible_hose_families"].split("|"))
            incompatible = sorted(hose_families - compatible_families)
            if incompatible:
                errors.append(f"{label}: bay {bay_id} cannot load hose families {incompatible}")
            bay_loads[bay_id].append(
                {
                    "trip_id": trip_id,
                    "load_start": load_start,
                    "hose_families": hose_families,
                }
            )

        vehicle_trips[vehicle_id].append(
            {
                "trip_id": trip_id,
                "load_start": load_start,
                "return_time": return_time,
                "elapsed": trip_elapsed,
                "distance": trip_distance,
            }
        )

    for slot_start, count in slot_usage.items():
        capacity = int(data["loading_slots"][slot_start]["rack_capacity"])
        if count > capacity:
            errors.append(f"Loading slot {slot_start} has {count} trips but capacity is {capacity}")
    for (slot_start, bay_id), count in bay_slot_usage.items():
        if count > 1:
            errors.append(f"Loading slot {slot_start} assigns {count} trips to bay {bay_id}")
    for bay_id, loads in bay_loads.items():
        loads.sort(key=lambda item: (item["load_start"], item["trip_id"]))
        for previous, current in zip(loads, loads[1:]):
            cleanout_min, cleanout_cost = cleaning_requirement(
                data,
                previous["hose_families"],
                current["hose_families"],
            )
            total_cleaning_cost += cleanout_cost
            earliest = previous["load_start"] + float(cfg["loading_duration_min"]) + cleanout_min
            if current["load_start"] + tol < earliest:
                errors.append(
                    f"Bay {bay_id}: trip {current['trip_id']} starts before cleanout after {previous['trip_id']} finishes"
                )

    missing = sorted(set(data["orders"]) - set(delivered))
    if missing:
        errors.append(f"Missing orders: {missing[:30]}")

    for station_id, station in data["stations"].items():
        order_ids = [oid for oid, order in data["orders"].items() if order["station_id"] == station_id]
        if not order_ids:
            continue
        services = {station_service_item for station_service_item in station_service.get(station_id, [])}
        if station["split_allowed"] == "0" and len(services) > 1:
            errors.append(f"Station {station_id}: orders must be delivered in one trip and one visit")

    ordered_products_by_station: dict[str, set[str]] = defaultdict(set)
    delivered_keys_by_station_product: dict[tuple[str, str], set[tuple[str, int]]] = defaultdict(set)
    for order_id, order in data["orders"].items():
        ordered_products_by_station[order["station_id"]].add(order["product_id"])
        if order_id in delivered:
            info = delivered[order_id]
            delivered_keys_by_station_product[order["station_id"], order["product_id"]].add((info["trip_id"], info["sequence"]))
    for rule in data["product_rules"]:
        sid = rule["station_id"]
        if rule["rule"] != "same_trip_required":
            continue
        a, b = rule["product_a"], rule["product_b"]
        if a in ordered_products_by_station[sid] and b in ordered_products_by_station[sid]:
            if delivered_keys_by_station_product[sid, a] != delivered_keys_by_station_product[sid, b]:
                errors.append(f"Station {sid}: products {a} and {b} must be delivered on the same trip and visit")

    for vehicle_id, trips in vehicle_trips.items():
        trips.sort(key=lambda item: item["load_start"])
        if len(trips) > int(data["vehicles"][vehicle_id]["max_trips"]):
            errors.append(f"Vehicle {vehicle_id}: exceeds max_trips")
        work = sum(item["elapsed"] for item in trips)
        if work - float(data["vehicles"][vehicle_id]["work_limit_min"]) > tol:
            errors.append(f"Vehicle {vehicle_id}: exceeds work_limit_min")
        for previous, current in zip(trips, trips[1:]):
            earliest = previous["return_time"] + float(cfg["turnaround_min"])
            if current["load_start"] + tol < earliest:
                errors.append(
                    f"Vehicle {vehicle_id}: trip {current['trip_id']} loads before turnaround after {previous['trip_id']}"
                )

    travel_cost = 0.0
    for vehicle_id, trips in vehicle_trips.items():
        rate = float(data["vehicles"][vehicle_id]["cost_per_km"])
        travel_cost += sum(item["distance"] for item in trips) * rate

    total_cost = (
        total_fixed
        + travel_cost
        + total_hazmat
        + total_late_penalty
        + total_shortfall_penalty
        + total_slot_cost
        + total_bay_cost
        + total_cleaning_cost
    )
    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "objective": total_cost,
        "total_cost": total_cost,
        "total_distance_km": total_distance,
        "total_hazmat_surcharge": total_hazmat,
        "total_late_penalty": total_late_penalty,
        "total_shortfall_penalty": total_shortfall_penalty,
        "loading_slot_cost": total_slot_cost,
        "loading_bay_cost": total_bay_cost,
        "terminal_cleaning_cost": total_cleaning_cost,
        "trip_count": sum(len(items) for items in vehicle_trips.values()),
        "served_orders": len(delivered),
        "errors": errors[:300],
        "warnings": warnings[:100],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    ENV_NAME,
    VEHICLE_CLASS_RANK,
    cleaning_requirement,
    evaluate,
    load_data,
    travel,
)


BLUEPRINTS = [
    ("T01", ["S03", "S02", "S01"], {"S03": ["M"], "S02": ["R"], "S01": ["F"]}),
    ("T02", ["S09", "S27", "S28"], {"S09": ["M"], "S27": ["R"], "S28": ["F"]}),
    ("T10", ["S14", "S15", "S16"], {"S14": ["M"], "S15": ["R"], "S16": ["F"]}),
    ("T03", ["S24", "S25", "S26"], {"S24": ["M"], "S25": ["R"], "S26": ["F"]}),
    ("T03", ["S18", "S17"], {"S18": ["M"], "S17": ["R"]}),
    ("T04", ["S23", "S10", "S04", "S08"], {"S23": ["M"], "S10": ["M"], "S04": ["R"], "S08": ["F"]}),
    ("T05", ["S19"], {"S19": ["M", "R", "F"]}),
    ("T06", ["S29", "S30"], {"S29": ["M", "R"], "S30": ["F"]}),
    ("T11", ["S31", "S32"], {"S31": ["M"], "S32": ["F"]}),
    ("T01", ["S05", "S07", "S06"], {"S05": ["M"], "S07": ["R"], "S06": ["F"]}),
    ("T02", ["S11", "S12", "S13"], {"S11": ["M"], "S12": ["R"], "S13": ["F"]}),
    ("T09", ["S21", "S20", "S22"], {"S21": ["M"], "S20": ["R"], "S22": ["F"]}),
]

Blueprint = tuple[str, list[str], dict[str, list[str]]]


def orders_by_station(data: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    for order in data["orders"].values():
        grouped[order["station_id"]].append(order)
    for station_orders in grouped.values():
        station_orders.sort(key=lambda row: (-float(row["demand_liters"]), row["order_id"]))
    return grouped


def compatible_compartments(
    data: dict[str, Any],
    vehicle_id: str,
    product_id: str,
    allowed_groups: list[str],
    used: set[str],
) -> list[dict[str, str]]:
    rows = []
    for compartment in data["compartments"][vehicle_id].values():
        if compartment["compartment_id"] in used:
            continue
        if compartment["group"] not in allowed_groups:
            continue
        if product_id not in compartment["compatible_products"].split("|"):
            continue
        rows.append(compartment)
    return sorted(rows, key=lambda row: (float(row["capacity_liters"]), row["compartment_id"]))


def build_deliveries(
    data: dict[str, Any],
    vehicle_id: str,
    route: list[str],
    group_plan: dict[str, list[str]],
) -> tuple[list[dict[str, Any]], dict[str, float], set[str]]:
    grouped = orders_by_station(data)
    order_items: list[tuple[int, str, dict[str, str]]] = []
    hose_families: set[str] = set()
    for sequence, station_id in enumerate(route, start=1):
        for order in grouped[station_id]:
            order_items.append((sequence, station_id, order))
            hose_families.add(data["products"][order["product_id"]]["hose_family"])

    candidates_by_order: dict[str, list[dict[str, str]]] = {}
    for _, station_id, order in order_items:
        candidates = [
            row
            for row in compatible_compartments(data, vehicle_id, order["product_id"], group_plan[station_id], set())
            if float(row["capacity_liters"]) + 1e-6 >= float(order["min_liters"])
        ]
        if not candidates:
            raise RuntimeError(f"No large enough compartment for {vehicle_id} {station_id} {order['order_id']}")
        candidates_by_order[order["order_id"]] = candidates

    search_items = sorted(
        order_items,
        key=lambda item: (
            len(candidates_by_order[item[2]["order_id"]]),
            -float(item[2]["shortfall_penalty_per_liter"]),
            -float(item[2]["demand_liters"]),
            item[2]["order_id"],
        ),
    )
    best: tuple[tuple[float, float, float], dict[str, dict[str, Any]]] | None = None

    def recurse(index: int, used: set[str], assignment: dict[str, dict[str, Any]]) -> None:
        nonlocal best
        if index == len(search_items):
            shortfall_cost = 0.0
            total_slack = 0.0
            underfill_liters = 0.0
            for info in assignment.values():
                order = info["order"]
                quantity = info["quantity"]
                shortfall = max(0.0, float(order["demand_liters"]) - quantity)
                shortfall_cost += shortfall * float(order["shortfall_penalty_per_liter"])
                underfill_liters += shortfall
                total_slack += max(0.0, float(info["compartment"]["capacity_liters"]) - quantity)
            score = (shortfall_cost, underfill_liters, total_slack)
            if best is None or score < best[0]:
                best = (score, {key: value.copy() for key, value in assignment.items()})
            return

        sequence, station_id, order = search_items[index]
        ordered_candidates = sorted(
            candidates_by_order[order["order_id"]],
            key=lambda row: (
                max(0.0, float(order["demand_liters"]) - float(row["capacity_liters"]))
                * float(order["shortfall_penalty_per_liter"]),
                max(0.0, float(row["capacity_liters"]) - float(order["demand_liters"])),
                row["compartment_id"],
            ),
        )
        for compartment in ordered_candidates:
            compartment_id = compartment["compartment_id"]
            if compartment_id in used:
                continue
            quantity = min(float(order["demand_liters"]), float(compartment["capacity_liters"]))
            if quantity + 1e-6 < float(order["min_liters"]):
                continue
            assignment[order["order_id"]] = {
                "order": order,
                "sequence": sequence,
                "station_id": station_id,
                "compartment": compartment,
                "quantity": quantity,
            }
            used.add(compartment_id)
            recurse(index + 1, used, assignment)
            used.remove(compartment_id)
            assignment.pop(order["order_id"], None)

    recurse(0, set(), {})
    if best is None:
        raise RuntimeError(f"No feasible compartment assignment for {vehicle_id} route {'-'.join(route)}")

    service_liters: dict[str, float] = defaultdict(float)
    deliveries: list[dict[str, Any]] = []
    by_order = best[1]
    for sequence, station_id, order in order_items:
        info = by_order[order["order_id"]]
        quantity = info["quantity"]
        service_liters[station_id] += quantity
        deliveries.append(
            {
                "order_id": order["order_id"],
                "stop_sequence": sequence,
                "compartment_id": info["compartment"]["compartment_id"],
                "quantity_liters": round(quantity, 3),
            }
        )
    return deliveries, service_liters, hose_families


def nearest_rest(data: dict[str, Any], node_id: str) -> str:
    return min(data["rest_stops"], key=lambda rest: travel(data, node_id, rest)[0])


def schedule_stops(
    data: dict[str, Any],
    route: list[str],
    load_start: int,
    service_liters: dict[str, float],
) -> list[dict[str, Any]]:
    cfg = data["config"]
    stops: list[dict[str, Any]] = []
    current_node = cfg["depot_id"]
    current_time = load_start + float(cfg["loading_duration_min"])
    reset_time = current_time

    def append_rest_if_needed(next_node: str, projected_service: float) -> None:
        nonlocal current_node, current_time, reset_time
        travel_to_next = travel(data, current_node, next_node)[0]
        if current_time + travel_to_next + projected_service - reset_time <= float(cfg["driver_break_after_min"]):
            return
        rest = nearest_rest(data, current_node)
        rest_travel = travel(data, current_node, rest)[0]
        arrival = current_time + rest_travel
        departure = arrival + float(cfg["driver_break_duration_min"])
        stops.append(
            {
                "node_id": rest,
                "arrival_min": arrival,
                "departure_min": departure,
            }
        )
        current_node = rest
        current_time = departure
        reset_time = departure

    for station_id in route:
        station = data["stations"][station_id]
        service = float(station["fixed_service_min"]) + service_liters[station_id] / float(cfg["service_liters_per_min"])
        append_rest_if_needed(station_id, service)
        travel_min = travel(data, current_node, station_id)[0]
        arrival = max(current_time + travel_min, float(station["earliest_min"]))
        departure = arrival + service
        stops.append(
            {
                "node_id": station_id,
                "arrival_min": arrival,
                "departure_min": departure,
            }
        )
        current_node = station_id
        current_time = departure
    append_rest_if_needed(data["config"]["depot_id"], 0.0)
    return stops


def trip_return_time(data: dict[str, Any], trip: dict[str, Any]) -> float:
    if not trip["stops"]:
        return float(trip["load_start_min"]) + float(data["config"]["loading_duration_min"])
    last = trip["stops"][-1]
    return float(last["departure_min"]) + travel(data, last["node_id"], data["config"]["depot_id"])[0]


def bay_can_load(data: dict[str, Any], bay_id: str, vehicle_id: str, hose_families: set[str]) -> bool:
    bay = data["loading_bays"][bay_id]
    vehicle = data["vehicles"][vehicle_id]
    if VEHICLE_CLASS_RANK[vehicle["vehicle_class"]] > VEHICLE_CLASS_RANK[bay["max_vehicle_class"]]:
        return False
    return hose_families <= set(bay["compatible_hose_families"].split("|"))


def route_rank(station_id: str, group_plan: dict[str, list[str]]) -> int:
    return min({"M": 0, "R": 1, "F": 2}[group] for group in group_plan[station_id])


def route_variants(route: list[str], group_plan: dict[str, list[str]]) -> list[list[str]]:
    variants: list[list[str]] = []
    for perm in itertools.permutations(route):
        ranks = [route_rank(station, group_plan) for station in perm]
        if ranks == sorted(ranks):
            variants.append(list(perm))
    return variants or [route]


def route_distance(data: dict[str, Any], route: list[str]) -> float:
    nodes = [data["config"]["depot_id"]] + route + [data["config"]["depot_id"]]
    return sum(travel(data, a, b)[1] for a, b in zip(nodes, nodes[1:]))


def choose_best_route(
    data: dict[str, Any],
    route: list[str],
    group_plan: dict[str, list[str]],
) -> list[str]:
    candidates = route_variants(route, group_plan)
    return min(
        candidates,
        key=lambda candidate: (
            route_distance(data, candidate),
            sum(float(data["stations"][station]["preferred_latest_min"]) for station in candidate),
            "-".join(candidate),
        ),
    )


def choose_slot_bay(
    data: dict[str, Any],
    vehicle_id: str,
    hose_families: set[str],
    earliest: float,
    slot_usage: Counter[int],
    bay_schedules: dict[str, list[dict[str, Any]]],
) -> tuple[int, str]:
    options: list[tuple[float, int, str, float]] = []
    for start in sorted(data["loading_slots"]):
        if start + 1e-6 < earliest:
            continue
        if slot_usage[start] < int(data["loading_slots"][start]["rack_capacity"]):
            for bay_id in sorted(data["loading_bays"], key=lambda bid: (float(data["loading_bays"][bid]["bay_cost"]), bid)):
                if not bay_can_load(data, bay_id, vehicle_id, hose_families):
                    continue
                loads = sorted(bay_schedules.get(bay_id, []), key=lambda item: item["load_start"])
                if any(abs(load["load_start"] - start) < 1e-6 for load in loads):
                    continue
                clean_cost = 0.0
                feasible = True
                for load in loads:
                    if load["load_start"] < start:
                        cleanout_min, candidate_clean_cost = cleaning_requirement(data, load["hose_families"], hose_families)
                        earliest_after_clean = load["load_start"] + float(data["config"]["loading_duration_min"]) + cleanout_min
                        if start + 1e-6 < earliest_after_clean:
                            feasible = False
                            break
                        clean_cost = max(clean_cost, candidate_clean_cost)
                    else:
                        cleanout_min, candidate_clean_cost = cleaning_requirement(data, hose_families, load["hose_families"])
                        earliest_after_clean = start + float(data["config"]["loading_duration_min"]) + cleanout_min
                        if load["load_start"] + 1e-6 < earliest_after_clean:
                            feasible = False
                            break
                        clean_cost = max(clean_cost, candidate_clean_cost)
                if feasible:
                    options.append((start + float(data["loading_bays"][bay_id]["bay_cost"]) + clean_cost * 0.02, start, bay_id, clean_cost))
    if not options:
        raise RuntimeError("No loading slot and bay combination available")
    _, start, bay_id, _ = min(options)
    slot_usage[start] += 1
    bay_schedules[bay_id].append({"load_start": start, "hose_families": set(hose_families)})
    return start, bay_id


def build_solution(data: dict[str, Any], blueprints: list[Blueprint]) -> dict[str, Any]:
    slot_usage: Counter[int] = Counter()
    bay_schedules: dict[str, list[dict[str, Any]]] = defaultdict(list)
    vehicle_available: dict[str, float] = defaultdict(lambda: float(data["config"]["shift_start_min"]))
    vehicle_trip_count: Counter[str] = Counter()
    trips: list[dict[str, Any]] = []

    for vehicle_id, route, group_plan in blueprints:
        vehicle_trip_count[vehicle_id] += 1
        route = choose_best_route(data, route, group_plan)
        earliest = vehicle_available[vehicle_id]
        deliveries, service_liters, hose_families = build_deliveries(data, vehicle_id, route, group_plan)
        load_start, bay_id = choose_slot_bay(data, vehicle_id, hose_families, earliest, slot_usage, bay_schedules)
        stops = schedule_stops(data, route, load_start, service_liters)
        trip = {
            "vehicle_id": vehicle_id,
            "trip_id": f"{vehicle_id}_{vehicle_trip_count[vehicle_id]}",
            "bay_id": bay_id,
            "load_start_min": load_start,
            "stops": stops,
            "deliveries": deliveries,
        }
        vehicle_available[vehicle_id] = trip_return_time(data, trip) + float(data["config"]["turnaround_min"])
        trips.append(trip)
    return {"trips": trips}


def blueprint_earliest(data: dict[str, Any], blueprint: Blueprint) -> float:
    return min(float(data["stations"][station]["earliest_min"]) for station in blueprint[1])


def blueprint_preferred(data: dict[str, Any], blueprint: Blueprint) -> float:
    return min(float(data["stations"][station]["preferred_latest_min"]) for station in blueprint[1])


def blueprint_family_key(data: dict[str, Any], blueprint: Blueprint) -> str:
    station_set = set(blueprint[1])
    families = {
        data["products"][order["product_id"]]["hose_family"]
        for order in data["orders"].values()
        if order["station_id"] in station_set
    }
    return "|".join(sorted(families))


def swap_vehicles(
    blueprints: list[Blueprint],
    swaps: dict[tuple[str, ...], str],
) -> list[Blueprint]:
    return [(swaps.get(tuple(route), vehicle), route, group_plan) for vehicle, route, group_plan in blueprints]


def consolidate_blueprints(
    blueprints: list[Blueprint],
    removed_routes: set[tuple[str, ...]],
    merged_trip: Blueprint,
) -> list[Blueprint]:
    consolidated = [item for item in blueprints if tuple(item[1]) not in removed_routes]
    consolidated.append(merged_trip)
    return consolidated


def blueprint_families() -> list[list[Blueprint]]:
    early_swap = {
        ("S03", "S02", "S01"): "T02",
        ("S09", "S27", "S28"): "T01",
    }
    high_capacity_second_trip = {
        ("S18", "S17"): "T10",
    }
    t09_second_trip = {
        ("S18", "S17"): "T09",
        ("S21", "S20", "S22"): "T10",
    }
    variants = [
        BLUEPRINTS,
        swap_vehicles(BLUEPRINTS, early_swap),
        swap_vehicles(BLUEPRINTS, high_capacity_second_trip),
        swap_vehicles(BLUEPRINTS, {**early_swap, **high_capacity_second_trip}),
        swap_vehicles(BLUEPRINTS, t09_second_trip),
        swap_vehicles(BLUEPRINTS, {**early_swap, **t09_second_trip}),
    ]
    strongest_swap = swap_vehicles(BLUEPRINTS, {**early_swap, **high_capacity_second_trip})
    variants.extend(
        [
            consolidate_blueprints(
                strongest_swap,
                {("S19",), ("S29", "S30")},
                ("T05", ["S19", "S30", "S29"], {"S19": ["M", "R"], "S30": ["M"], "S29": ["F"]}),
            ),
            consolidate_blueprints(
                strongest_swap,
                {("S19",), ("S29", "S30")},
                ("T06", ["S30", "S19", "S29"], {"S30": ["M"], "S19": ["M", "R"], "S29": ["F"]}),
            ),
        ]
    )
    unique: list[list[Blueprint]] = []
    seen: set[tuple[tuple[str, tuple[str, ...]], ...]] = set()
    for variant in variants:
        signature = tuple((vehicle, tuple(route)) for vehicle, route, _ in variant)
        if signature not in seen:
            seen.add(signature)
            unique.append(variant)
    return unique


def blueprint_orders(data: dict[str, Any]) -> list[list[Blueprint]]:
    strategies: list[list[Blueprint]] = []
    for family in blueprint_families():
        strategies.extend(
            [
                family,
                sorted(family, key=lambda item: (blueprint_earliest(data, item), item[0], item[1][0])),
                sorted(family, key=lambda item: (blueprint_preferred(data, item), item[0], item[1][0])),
                sorted(family, key=lambda item: (blueprint_family_key(data, item), blueprint_earliest(data, item), item[0])),
                sorted(family, key=lambda item: (len(item[1]), blueprint_earliest(data, item), item[0])),
                sorted(family, key=lambda item: (item[0], blueprint_earliest(data, item), item[1][0])),
                list(reversed(family)),
            ]
        )
    unique: list[list[Blueprint]] = []
    seen: set[tuple[tuple[str, tuple[str, ...]], ...]] = set()
    for strategy in strategies:
        signature = tuple((vehicle, tuple(route)) for vehicle, route, _ in strategy)
        if signature not in seen:
            seen.add(signature)
            unique.append(list(strategy))
    return unique


def write_solution(path: Path, solution: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def route_signature(solution: dict[str, Any]) -> list[str]:
    signature = []
    for trip in solution["trips"]:
        stations = [stop["node_id"] for stop in trip["stops"] if stop["node_id"].startswith("S")]
        signature.append(f"{trip['trip_id']}:{'-'.join(stations)}")
    return signature


def solve(env_dir: Path, output: Path) -> dict[str, Any]:
    started = time.time()
    data = load_data(env_dir)
    best_solution: dict[str, Any] | None = None
    best_evaluation: dict[str, Any] | None = None
    evaluated = 0
    failed_candidates = 0
    for strategy in blueprint_orders(data):
        try:
            candidate = build_solution(data, strategy)
        except RuntimeError:
            failed_candidates += 1
            continue
        write_solution(output, candidate)
        evaluation = evaluate(output, env_dir)
        evaluated += 1
        if not evaluation.get("feasible"):
            continue
        if best_evaluation is None or evaluation["total_cost"] < best_evaluation["total_cost"]:
            best_solution = candidate
            best_evaluation = evaluation
    if best_solution is None or best_evaluation is None:
        raise RuntimeError("Reference search did not find a feasible solution")
    write_solution(output, best_solution)
    evaluation = best_evaluation
    return {
        "task_name": ENV_NAME,
        "solution_path": str(output),
        "objective": evaluation["total_cost"],
        "total_cost": evaluation["total_cost"],
        "best_bound": None,
        "method": "multi-candidate district sweep with exact per-trip compartment assignment, bay cleanout scheduling, vehicle-swap and route-consolidation neighborhoods, and intra-trip route ordering",
        "candidate_count": evaluated,
        "failed_candidate_count": failed_candidates,
        "route_variant_count": sum(len(route_variants(route, group_plan)) for _, route, group_plan in BLUEPRINTS),
        "route_signature": route_signature(best_solution),
        "elapsed_seconds": round(time.time() - started, 4),
        "evaluation": {
            key: evaluation[key]
            for key in (
                "feasible",
                "total_cost",
                "total_distance_km",
                "total_hazmat_surcharge",
                "total_late_penalty",
                "total_shortfall_penalty",
                "trip_count",
                "served_orders",
            )
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/fuel_tanker_compartment_routing_solution.json"), type=Path)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    result = solve(args.env_dir, args.output)
    print(json.dumps(result, indent=None if args.quiet else 2, sort_keys=True))


if __name__ == "__main__":
    main()

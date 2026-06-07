#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "wildfire_bus_evacuation_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def number(value: Any, default: float | None = None) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        if default is None:
            raise
        return default
    if not math.isfinite(result):
        if default is None:
            raise ValueError(f"non-finite number: {value!r}")
        return default
    return result


def integer(value: Any, field: str, errors: list[str], minimum: int = 0) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError):
        errors.append(f"{field} must be an integer, got {value!r}.")
        return minimum
    if result < minimum:
        errors.append(f"{field} must be at least {minimum}, got {result}.")
    return result


def truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "open", "active"}
    return False


def load_data(env_dir: Path) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    depots = {row["depot_id"]: coerce_row(row) for row in read_csv(data_dir / "depots.csv")}
    buses = {row["bus_id"]: coerce_row(row) for row in read_csv(data_dir / "buses.csv")}
    shelters = {row["shelter_id"]: coerce_row(row) for row in read_csv(data_dir / "shelters.csv")}
    pickups = {row["pickup_id"]: coerce_row(row) for row in read_csv(data_dir / "pickup_sites.csv")}
    corridors = {row["corridor_id"]: coerce_row(row) for row in read_csv(data_dir / "corridors.csv")}
    scenarios = {row["scenario_id"]: coerce_row(row) for row in read_csv(data_dir / "scenarios.csv")}
    demand = {
        (row["scenario_id"], row["pickup_id"]): coerce_row(row)
        for row in read_csv(data_dir / "scenario_pickup_demand.csv")
    }
    impacts = {
        (row["scenario_id"], row["corridor_id"]): coerce_row(row)
        for row in read_csv(data_dir / "scenario_corridor_impacts.csv")
    }
    return {
        "config": config,
        "depots": depots,
        "buses": buses,
        "shelters": shelters,
        "pickups": pickups,
        "corridors": corridors,
        "scenarios": scenarios,
        "demand": demand,
        "impacts": impacts,
    }


def coerce_row(row: dict[str, str]) -> dict[str, Any]:
    coerced: dict[str, Any] = {}
    for key, value in row.items():
        if value is None:
            coerced[key] = value
            continue
        text = value.strip()
        if text == "":
            coerced[key] = text
            continue
        try:
            if "." not in text and "e" not in text.lower():
                coerced[key] = int(text)
            else:
                coerced[key] = float(text)
        except ValueError:
            coerced[key] = text
    return coerced


def node(data: dict[str, Any], node_id: str) -> dict[str, Any] | None:
    return data["depots"].get(node_id) or data["shelters"].get(node_id) or data["pickups"].get(node_id)


def distance(a: dict[str, Any], b: dict[str, Any]) -> float:
    return math.hypot(number(a["x"]) - number(b["x"]), number(a["y"]) - number(b["y"]))


def travel_time(
    data: dict[str, Any],
    scenario_id: str,
    corridor_id: str,
    origin_id: str,
    destination_id: str,
    active_corridors: set[str],
) -> float:
    config = data["config"]
    scenario = data["scenarios"][scenario_id]
    impact = data["impacts"][(scenario_id, corridor_id)]
    origin = node(data, origin_id)
    destination = node(data, destination_id)
    if origin is None or destination is None:
        raise ValueError(f"unknown route node {origin_id!r}->{destination_id!r}")
    base = distance(origin, destination) * number(config["minutes_per_distance_unit"])
    base += number(config["base_intersection_delay_min"])
    multiplier = number(scenario["global_travel_multiplier"]) * number(impact["travel_multiplier"])
    if corridor_id in active_corridors:
        multiplier *= number(data["corridors"][corridor_id]["travel_time_factor_if_active"])
    return base * multiplier


def adjusted_corridor_capacity(data: dict[str, Any], scenario_id: str, corridor_id: str, active_corridors: set[str]) -> int:
    impact = data["impacts"][(scenario_id, corridor_id)]
    capacity = int(impact["capacity_trips"])
    if corridor_id in active_corridors:
        capacity += int(data["corridors"][corridor_id]["capacity_bonus_trips"])
    return capacity


def adjusted_latest_departure(data: dict[str, Any], scenario_id: str, corridor_id: str, active_corridors: set[str]) -> float:
    impact = data["impacts"][(scenario_id, corridor_id)]
    latest = number(impact["latest_safe_departure_min"])
    if corridor_id in active_corridors:
        latest += number(data["corridors"][corridor_id]["closure_extension_min"])
    return latest


def parse_solution(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict):
        return None, ["Top-level solution must be a JSON object."]
    return payload, []


def unique_map(rows: Any, key: str, label: str, errors: list[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(rows, list):
        errors.append(f"{label} must be a list.")
        return {}
    result: dict[str, dict[str, Any]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"{label}[{index}] must be an object.")
            continue
        value = row.get(key)
        if not isinstance(value, str) or not value:
            errors.append(f"{label}[{index}] missing {key}.")
            continue
        if value in result:
            errors.append(f"Duplicate {label} entry for {value}.")
            continue
        result[value] = row
    return result


def evaluate(solution_path: Path, env_dir: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    errors: list[str] = []
    payload, parse_errors = parse_solution(solution_path)
    errors.extend(parse_errors)
    if payload is None:
        return result_payload(errors)

    shelter_rows = unique_map(payload.get("shelters"), "shelter_id", "shelters", errors)
    staging_rows = unique_map(payload.get("staging"), "bus_id", "staging", errors)
    corridor_rows = unique_map(payload.get("contraflow"), "corridor_id", "contraflow", errors)
    scenario_rows = unique_map(payload.get("scenario_plans"), "scenario_id", "scenario_plans", errors)

    known_shelters = set(data["shelters"])
    known_buses = set(data["buses"])
    known_corridors = set(data["corridors"])
    known_scenarios = set(data["scenarios"])
    for missing in sorted(known_shelters - set(shelter_rows)):
        errors.append(f"Missing shelter decision for {missing}.")
    for extra in sorted(set(shelter_rows) - known_shelters):
        errors.append(f"Unknown shelter_id {extra}.")
    for missing in sorted(known_buses - set(staging_rows)):
        errors.append(f"Missing staging decision for {missing}.")
    for extra in sorted(set(staging_rows) - known_buses):
        errors.append(f"Unknown bus_id {extra}.")
    for missing in sorted(known_corridors - set(corridor_rows)):
        errors.append(f"Missing contraflow decision for {missing}.")
    for extra in sorted(set(corridor_rows) - known_corridors):
        errors.append(f"Unknown corridor_id {extra}.")
    for missing in sorted(known_scenarios - set(scenario_rows)):
        errors.append(f"Missing scenario plan for {missing}.")
    for extra in sorted(set(scenario_rows) - known_scenarios):
        errors.append(f"Unknown scenario_id {extra}.")

    open_shelters = {sid for sid, row in shelter_rows.items() if truthy(row.get("open"))}
    active_corridors = {cid for cid, row in corridor_rows.items() if truthy(row.get("active"))}
    if len(open_shelters) > int(config["max_open_shelters"]):
        errors.append(f"Opened {len(open_shelters)} shelters but max_open_shelters is {config['max_open_shelters']}.")
    if len(active_corridors) > int(config["max_active_corridors"]):
        errors.append(f"Activated {len(active_corridors)} corridors but max_active_corridors is {config['max_active_corridors']}.")
    backup_open = sum(1 for sid in open_shelters if truthy(data["shelters"][sid]["backup_power"]))
    if backup_open < int(config["min_backup_power_shelters"]):
        errors.append("Not enough open shelters with backup power.")

    depot_bus_count: defaultdict[str, int] = defaultdict(int)
    first_stage_cost = 0.0
    for sid in open_shelters:
        first_stage_cost += number(data["shelters"][sid]["open_cost"])
    for cid in active_corridors:
        first_stage_cost += number(data["corridors"][cid]["activation_cost"])
    bus_stage_depot: dict[str, str] = {}
    for bus_id, row in staging_rows.items():
        depot_id = row.get("depot_id")
        if depot_id not in data["depots"]:
            errors.append(f"Bus {bus_id} staged at unknown depot {depot_id!r}.")
            continue
        bus_stage_depot[bus_id] = str(depot_id)
        depot_bus_count[str(depot_id)] += 1
        first_stage_cost += number(data["depots"][str(depot_id)]["stage_cost_per_bus"])
    for depot_id, count in depot_bus_count.items():
        if count > int(data["depots"][depot_id]["stage_capacity"]):
            errors.append(f"Depot {depot_id} stages {count} buses beyond capacity {data['depots'][depot_id]['stage_capacity']}.")
    if first_stage_cost > number(config["planning_budget"]) + number(config["quantity_tolerance"]):
        errors.append(f"First-stage cost {first_stage_cost:.2f} exceeds planning budget {config['planning_budget']}.")

    scenario_costs: dict[str, float] = {}
    scenario_diagnostics: dict[str, Any] = {}
    for scenario_id in sorted(known_scenarios & set(scenario_rows)):
        scenario_cost, diagnostics = evaluate_scenario(
            data,
            scenario_id,
            scenario_rows[scenario_id],
            open_shelters,
            active_corridors,
            bus_stage_depot,
            errors,
        )
        scenario_costs[scenario_id] = scenario_cost
        scenario_diagnostics[scenario_id] = diagnostics

    expected_cost = sum(
        number(data["scenarios"][sid]["probability"]) * cost
        for sid, cost in scenario_costs.items()
    )
    tail_cost = compute_cvar_tail(data, scenario_costs)
    objective = first_stage_cost + expected_cost + number(config["tail_risk_weight"]) * tail_cost
    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "first_stage_cost": first_stage_cost,
        "expected_scenario_cost": expected_cost,
        "tail_risk_cost": tail_cost,
        "scenario_costs": scenario_costs,
        "scenario_diagnostics": scenario_diagnostics,
    }


def evaluate_scenario(
    data: dict[str, Any],
    scenario_id: str,
    plan: dict[str, Any],
    open_shelters: set[str],
    active_corridors: set[str],
    bus_stage_depot: dict[str, str],
    errors: list[str],
) -> tuple[float, dict[str, Any]]:
    config = data["config"]
    scenario = data["scenarios"][scenario_id]
    demand = data["demand"]
    pickups = data["pickups"]
    bus_trips = plan.get("bus_trips", [])
    if not isinstance(bus_trips, list):
        errors.append(f"{scenario_id}: bus_trips must be a list.")
        bus_trips = []
    unserved_rows = unique_map(plan.get("unserved"), "pickup_id", f"{scenario_id}.unserved", errors)
    sip_rows = unique_map(plan.get("shelter_in_place"), "pickup_id", f"{scenario_id}.shelter_in_place", errors)
    for pickup_id in pickups:
        if pickup_id not in unserved_rows:
            errors.append(f"{scenario_id}: missing unserved row for {pickup_id}.")
        if pickup_id not in sip_rows:
            errors.append(f"{scenario_id}: missing shelter_in_place row for {pickup_id}.")

    by_bus: defaultdict[str, list[dict[str, Any]]] = defaultdict(list)
    delivered: defaultdict[str, dict[str, float]] = defaultdict(lambda: {"evacuees": 0.0, "wheelchair": 0.0, "pets": 0.0})
    shelter_load: defaultdict[str, dict[str, float]] = defaultdict(lambda: {"evacuees": 0.0, "wheelchair": 0.0, "pets": 0.0, "medical": 0.0})
    corridor_trips: defaultdict[str, int] = defaultdict(int)
    pickup_departure_buckets: defaultdict[tuple[str, int], int] = defaultdict(int)
    trip_cost = 0.0
    smoke_cost = 0.0
    late_cost = 0.0

    for index, trip in enumerate(bus_trips):
        if not isinstance(trip, dict):
            errors.append(f"{scenario_id}: bus_trips[{index}] must be an object.")
            continue
        bus_id = trip.get("bus_id")
        pickup_id = trip.get("pickup_id")
        shelter_id = trip.get("shelter_id")
        if bus_id not in data["buses"]:
            errors.append(f"{scenario_id}: trip {index} has unknown bus {bus_id!r}.")
            continue
        if pickup_id not in pickups:
            errors.append(f"{scenario_id}: trip {index} has unknown pickup {pickup_id!r}.")
            continue
        if shelter_id not in data["shelters"]:
            errors.append(f"{scenario_id}: trip {index} has unknown shelter {shelter_id!r}.")
            continue
        seq = integer(trip.get("sequence"), f"{scenario_id}:{bus_id}.sequence", errors, 1)
        depart = number(trip.get("depart_min"), -1.0)
        evacuees = integer(trip.get("evacuees"), f"{scenario_id}:{bus_id}:{seq}.evacuees", errors, 0)
        wheelchair = integer(trip.get("wheelchair"), f"{scenario_id}:{bus_id}:{seq}.wheelchair", errors, 0)
        pets = integer(trip.get("pets"), f"{scenario_id}:{bus_id}:{seq}.pets", errors, 0)
        if depart < 0:
            errors.append(f"{scenario_id}: trip {index} has invalid depart_min {trip.get('depart_min')!r}.")
        bus = data["buses"][bus_id]
        pickup = pickups[pickup_id]
        shelter = data["shelters"][shelter_id]
        if evacuees <= 0:
            errors.append(f"{scenario_id}: trip {index} carries no evacuees.")
        if evacuees > int(bus["capacity"]):
            errors.append(f"{scenario_id}: trip {index} exceeds capacity of bus {bus_id}.")
        if wheelchair > int(bus["wheelchair_slots"]):
            errors.append(f"{scenario_id}: trip {index} exceeds wheelchair slots of bus {bus_id}.")
        if wheelchair > evacuees or pets > evacuees:
            errors.append(f"{scenario_id}: trip {index} has wheelchair/pets above evacuee count.")
        if shelter_id not in open_shelters:
            errors.append(f"{scenario_id}: trip {index} sends evacuees to closed shelter {shelter_id}.")
        if int(shelter["smoke_safe_rating"]) < int(scenario["min_shelter_smoke_rating"]):
            errors.append(f"{scenario_id}: shelter {shelter_id} does not meet smoke safety rating for the scenario.")
        if (pickup["priority_class"] == "medical" or number(pickup["medical_share"]) >= 0.20) and not truthy(shelter["backup_power"]):
            errors.append(f"{scenario_id}: high-risk medical pickup {pickup_id} sent to shelter without backup power.")
        corridor_id = str(pickup["corridor_id"])
        latest = adjusted_latest_departure(data, scenario_id, corridor_id, active_corridors)
        if depart > latest + number(config["quantity_tolerance"]):
            errors.append(f"{scenario_id}: trip {index} departs {pickup_id} at {depart:.1f}, after safe time {latest:.1f}.")
        by_bus[bus_id].append({**trip, "_seq": seq, "_depart": depart})
        corridor_trips[corridor_id] += 1
        bucket = int(depart // 15)
        pickup_departure_buckets[(pickup_id, bucket)] += 1
        delivered[pickup_id]["evacuees"] += evacuees
        delivered[pickup_id]["wheelchair"] += wheelchair
        delivered[pickup_id]["pets"] += pets
        shelter_load[shelter_id]["evacuees"] += evacuees
        shelter_load[shelter_id]["wheelchair"] += wheelchair
        shelter_load[shelter_id]["pets"] += pets
        shelter_load[shelter_id]["medical"] += evacuees * number(pickup["medical_share"])
        route_time = travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, active_corridors)
        impact = data["impacts"][(scenario_id, corridor_id)]
        smoke_cost += evacuees * route_time * int(scenario["smoke_severity"]) * number(impact["smoke_risk_multiplier"]) * number(config["smoke_exposure_cost_per_person"]) / 60.0
        soft_target = max(0.0, latest - 35.0)
        late_cost += max(0.0, depart - soft_target) * evacuees * number(config["late_pickup_penalty_per_person_min"])

    for bus_id, trips in by_bus.items():
        trips.sort(key=lambda row: row["_seq"])
        if [row["_seq"] for row in trips] != list(range(1, len(trips) + 1)):
            errors.append(f"{scenario_id}: bus {bus_id} sequences must be contiguous from 1.")
        depot_id = bus_stage_depot.get(bus_id)
        if depot_id is None:
            continue
        current_node = depot_id
        current_time = number(data["depots"][depot_id]["release_delay_min"]) + number(scenario["warning_time_min"])
        bus_operating_start = current_time
        for trip in trips:
            pickup_id = str(trip["pickup_id"])
            shelter_id = str(trip["shelter_id"])
            corridor_id = str(data["pickups"][pickup_id]["corridor_id"])
            evacuees = number(trip["evacuees"])
            wheelchair = number(trip["wheelchair"])
            board_time = evacuees * number(config["load_time_per_person_min"]) + wheelchair * number(config["wheelchair_extra_board_min"])
            to_pickup = travel_time(data, scenario_id, corridor_id, current_node, pickup_id, active_corridors)
            earliest_depart = current_time + to_pickup + board_time
            depart = number(trip["depart_min"])
            if depart + 1e-6 < earliest_depart:
                errors.append(
                    f"{scenario_id}: bus {bus_id} seq {trip['_seq']} departs before it can reach and board "
                    f"({depart:.1f} < {earliest_depart:.1f})."
                )
            to_shelter = travel_time(data, scenario_id, corridor_id, pickup_id, shelter_id, active_corridors)
            unload_time = evacuees * number(config["unload_time_per_person_min"])
            current_time = depart + to_shelter + unload_time
            current_node = shelter_id
        trip_cost += max(0.0, current_time - bus_operating_start) * number(data["buses"][bus_id]["operating_cost_per_min"])
        if current_time - bus_operating_start > number(data["buses"][bus_id]["shift_limit_min"]) + 1e-6:
            errors.append(f"{scenario_id}: bus {bus_id} exceeds shift limit.")

    for (pickup_id, bucket), count in pickup_departure_buckets.items():
        bays = int(pickups[pickup_id]["boarding_bays"])
        if count > bays:
            errors.append(f"{scenario_id}: pickup {pickup_id} has {count} departures in 15-minute bucket {bucket}, above {bays} bays.")
    for corridor_id, count in corridor_trips.items():
        capacity = adjusted_corridor_capacity(data, scenario_id, corridor_id, active_corridors)
        if count > capacity:
            errors.append(f"{scenario_id}: corridor {corridor_id} has {count} trips above capacity {capacity}.")
    for shelter_id, load in shelter_load.items():
        shelter = data["shelters"][shelter_id]
        for key, cap_key in (
            ("evacuees", "capacity"),
            ("wheelchair", "wheelchair_capacity"),
            ("pets", "pet_capacity"),
            ("medical", "medical_beds"),
        ):
            if load[key] > number(shelter[cap_key]) + 1e-6:
                errors.append(f"{scenario_id}: shelter {shelter_id} {key} load {load[key]:.2f} exceeds {cap_key} {shelter[cap_key]}.")

    unserved_cost = 0.0
    sip_cost = 0.0
    fill_rates: dict[str, float] = {}
    for pickup_id, pickup in pickups.items():
        row = demand[(scenario_id, pickup_id)]
        unserved = quantities_for(unserved_rows.get(pickup_id, {}), errors, f"{scenario_id}:{pickup_id}:unserved")
        sip = quantities_for(sip_rows.get(pickup_id, {}), errors, f"{scenario_id}:{pickup_id}:shelter_in_place")
        dem_e = number(row["evacuees"])
        dem_w = number(row["wheelchair"])
        dem_p = number(row["pets"])
        for key, demand_value in (("evacuees", dem_e), ("wheelchair", dem_w), ("pets", dem_p)):
            total = delivered[pickup_id][key] + unserved[key] + sip[key]
            if abs(total - demand_value) > 1e-6:
                errors.append(f"{scenario_id}: {pickup_id} {key} accounted {total:.3f}, demand is {demand_value:.3f}.")
        if sip["evacuees"] > dem_e * number(pickup["shelter_in_place_limit_fraction"]) + 1e-6:
            errors.append(f"{scenario_id}: {pickup_id} shelter-in-place exceeds site limit.")
        if unserved["wheelchair"] > unserved["evacuees"] + 1e-6 or sip["wheelchair"] > sip["evacuees"] + 1e-6:
            errors.append(f"{scenario_id}: {pickup_id} wheelchair subsets exceed evacuee quantities.")
        if unserved["pets"] > unserved["evacuees"] + 1e-6 or sip["pets"] > sip["evacuees"] + 1e-6:
            errors.append(f"{scenario_id}: {pickup_id} pet subsets exceed evacuee quantities.")
        served = delivered[pickup_id]["evacuees"] + sip["evacuees"]
        fill_rate = served / dem_e if dem_e > 0 else 1.0
        fill_rates[pickup_id] = fill_rate
        if fill_rate + 1e-9 < number(pickup["service_floor"]):
            errors.append(f"{scenario_id}: {pickup_id} service fraction {fill_rate:.4f} below floor {pickup['service_floor']}.")
        priority_multiplier = {"medical": 2.1, "high": 1.55, "standard": 1.0, "remote": 0.9}[str(pickup["priority_class"])]
        unserved_cost += unserved["evacuees"] * number(config["unserved_penalty_per_person"]) * priority_multiplier
        unserved_cost += unserved["wheelchair"] * number(config["unserved_penalty_per_person"]) * (number(config["wheelchair_unserved_multiplier"]) - 1.0)
        unserved_cost += unserved["pets"] * number(config["unserved_penalty_per_person"]) * number(config["pet_unserved_multiplier"])
        sip_cost += sip["evacuees"] * number(config["shelter_in_place_penalty_per_person"]) * priority_multiplier

    protected = [pid for pid, row in pickups.items() if row["priority_class"] in {"high", "medical"}]
    others = [pid for pid, row in pickups.items() if row["priority_class"] in {"standard", "remote"}]
    for protected_id in protected:
        for other_id in others:
            if fill_rates[protected_id] + number(config["fairness_gap"]) + 1e-9 < fill_rates[other_id]:
                errors.append(f"{scenario_id}: fairness gap between {protected_id} and {other_id} is too large.")

    crowd_cost = 0.0
    for shelter_id, load in shelter_load.items():
        capacity = number(data["shelters"][shelter_id]["capacity"])
        excess = max(0.0, load["evacuees"] - 0.9 * capacity)
        crowd_cost += excess * excess * 6.0
    scenario_cost = trip_cost + smoke_cost + late_cost + unserved_cost + sip_cost + crowd_cost
    diagnostics = {
        "trip_cost": trip_cost,
        "smoke_cost": smoke_cost,
        "late_cost": late_cost,
        "unserved_cost": unserved_cost,
        "shelter_in_place_cost": sip_cost,
        "crowding_cost": crowd_cost,
        "fill_rates": fill_rates,
        "corridor_trips": dict(corridor_trips),
        "shelter_load": {sid: dict(load) for sid, load in shelter_load.items()},
    }
    return scenario_cost, diagnostics


def quantities_for(row: dict[str, Any], errors: list[str], label: str) -> dict[str, float]:
    result = {}
    for key in ("evacuees", "wheelchair", "pets"):
        try:
            value = number(row.get(key, 0), 0.0)
        except ValueError:
            value = 0.0
        if value < -1e-9:
            errors.append(f"{label}.{key} is negative.")
        result[key] = max(0.0, value)
    return result


def compute_cvar_tail(data: dict[str, Any], scenario_costs: dict[str, float]) -> float:
    if not scenario_costs:
        return 0.0
    alpha = number(data["config"]["tail_risk_alpha"])
    weighted = sorted(
        (
            (cost, number(data["scenarios"][scenario_id]["probability"]))
            for scenario_id, cost in scenario_costs.items()
        ),
        reverse=True,
    )
    tail_mass = max(1e-9, 1.0 - alpha)
    remaining = tail_mass
    total = 0.0
    for cost, probability in weighted:
        take = min(remaining, probability)
        total += take * cost
        remaining -= take
        if remaining <= 1e-12:
            break
    if remaining > 1e-9:
        total += remaining * weighted[-1][0]
    return total / tail_mass


def result_payload(errors: list[str]) -> dict[str, Any]:
    return {
        "feasible": False,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": None,
        "total_cost": None,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

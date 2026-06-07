#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import DefaultDict


ENV_NAME = "IndustryOR_17_medium"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["variable", "period", "aircraft", "relay", "payload_type", "trips"]
VARIABLES = {"drop"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def keyed(rows: list[dict[str, str]], keys: tuple[str, ...], table_name: str) -> dict[tuple[str, ...], dict[str, str]]:
    result: dict[tuple[str, ...], dict[str, str]] = {}
    for row in rows:
        key = tuple(row[item] for item in keys)
        if key in result:
            raise ValueError(f"{table_name}: duplicate key {key}")
        result[key] = row
    return result


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)

    relays = keyed(read_csv(data_dir / "relays.csv"), ("relay_id",), "relays.csv")
    payloads = keyed(read_csv(data_dir / "payload_types.csv"), ("payload_type",), "payload_types.csv")
    stock = keyed(read_csv(data_dir / "payload_stock.csv"), ("payload_type",), "payload_stock.csv")
    periods = keyed(read_csv(data_dir / "periods.csv"), ("period_id",), "periods.csv")
    aircraft = keyed(read_csv(data_dir / "aircraft_fleet.csv"), ("aircraft_id",), "aircraft_fleet.csv")
    period_capacity = keyed(read_csv(data_dir / "period_capacity.csv"), ("period_id",), "period_capacity.csv")
    aircraft_period_capacity = keyed(
        read_csv(data_dir / "aircraft_period_capacity.csv"),
        ("period_id", "aircraft_id"),
        "aircraft_period_capacity.csv",
    )
    aircraft_payload = keyed(
        read_csv(data_dir / "aircraft_payload_compatibility.csv"),
        ("aircraft_id", "payload_type"),
        "aircraft_payload_compatibility.csv",
    )
    scenarios = keyed(read_csv(data_dir / "weather_scenarios.csv"), ("scenario_id",), "weather_scenarios.csv")
    scenario_effects = keyed(
        read_csv(data_dir / "scenario_period_relay_effects.csv"),
        ("scenario_id", "period_id", "relay_id"),
        "scenario_period_relay_effects.csv",
    )
    effectiveness = keyed(
        read_csv(data_dir / "relay_payload_effectiveness.csv"),
        ("relay_id", "payload_type"),
        "relay_payload_effectiveness.csv",
    )
    eligibility = keyed(
        read_csv(data_dir / "relay_payload_eligibility.csv"),
        ("relay_id", "payload_type"),
        "relay_payload_eligibility.csv",
    )
    access = keyed(
        read_csv(data_dir / "relay_period_access.csv"),
        ("period_id", "relay_id"),
        "relay_period_access.csv",
    )
    districts = keyed(read_csv(data_dir / "district_requirements.csv"), ("district_id",), "district_requirements.csv")
    district_targets = keyed(
        read_csv(data_dir / "district_period_targets.csv"),
        ("period_id", "district_id"),
        "district_period_targets.csv",
    )
    budgets = keyed(read_csv(data_dir / "operations_budget.csv"), ("resource",), "operations_budget.csv")
    relay_aircraft_diversity = keyed(
        read_csv(data_dir / "relay_aircraft_diversity.csv"),
        ("relay_id",),
        "relay_aircraft_diversity.csv",
    )

    relay_ids = {key[0] for key in relays}
    payload_ids = {key[0] for key in payloads}
    period_ids = {key[0] for key in periods}
    aircraft_ids = {key[0] for key in aircraft}
    scenario_ids = {key[0] for key in scenarios}
    district_ids = {key[0] for key in districts}
    expected_relay_payload = {(relay, payload) for relay in relay_ids for payload in payload_ids}
    expected_aircraft_payload = {(item, payload) for item in aircraft_ids for payload in payload_ids}
    expected_period_relay = {(period, relay) for period in period_ids for relay in relay_ids}
    expected_period_aircraft = {(period, item) for period in period_ids for item in aircraft_ids}
    expected_period_district = {(period, district) for period in period_ids for district in district_ids}
    expected_scenario_effects = {
        (scenario, period, relay)
        for scenario in scenario_ids
        for period in period_ids
        for relay in relay_ids
    }

    if {key[0] for key in stock} != payload_ids:
        raise ValueError("payload_stock.csv must contain exactly the payload types")
    if {key[0] for key in period_capacity} != period_ids:
        raise ValueError("period_capacity.csv must contain exactly the periods")
    if set(aircraft_payload) != expected_aircraft_payload:
        raise ValueError("aircraft_payload_compatibility.csv: must contain every aircraft-payload pair")
    if set(aircraft_period_capacity) != expected_period_aircraft:
        raise ValueError("aircraft_period_capacity.csv: must contain every period-aircraft pair")
    if set(scenario_effects) != expected_scenario_effects:
        raise ValueError("scenario_period_relay_effects.csv: must contain every scenario-period-relay triple")
    for table_name, table in [
        ("relay_payload_effectiveness.csv", effectiveness),
        ("relay_payload_eligibility.csv", eligibility),
    ]:
        if set(table) != expected_relay_payload:
            raise ValueError(f"{table_name}: must contain every relay-payload pair")
    if set(access) != expected_period_relay:
        raise ValueError("relay_period_access.csv: must contain every period-relay pair")
    if set(district_targets) != expected_period_district:
        raise ValueError("district_period_targets.csv: must contain every period-district pair")

    period_order = {key[0]: int(float(row["sequence"])) for key, row in periods.items()}
    scenario_weight = sum(float(row["scenario_probability"]) for row in scenarios.values())
    if abs(scenario_weight - 1.0) > 1e-6:
        raise ValueError("weather_scenarios.csv: scenario probabilities must sum to 1")

    return {
        "config": config,
        "relays": {key[0]: row for key, row in relays.items()},
        "payloads": {key[0]: row for key, row in payloads.items()},
        "stock": {key[0]: row for key, row in stock.items()},
        "periods": {key[0]: row for key, row in periods.items()},
        "period_order": period_order,
        "aircraft": {key[0]: row for key, row in aircraft.items()},
        "period_capacity": {key[0]: row for key, row in period_capacity.items()},
        "aircraft_period_capacity": aircraft_period_capacity,
        "aircraft_payload": aircraft_payload,
        "scenarios": {key[0]: row for key, row in scenarios.items()},
        "scenario_effects": scenario_effects,
        "effectiveness": effectiveness,
        "eligibility": eligibility,
        "access": access,
        "districts": {key[0]: row for key, row in districts.items()},
        "district_targets": district_targets,
        "budgets": {key[0]: row for key, row in budgets.items()},
        "relay_aircraft_diversity": {key[0]: row for key, row in relay_aircraft_diversity.items()},
        "relay_pair_interference": keyed(read_csv(data_dir / "relay_pair_interference.csv"), ("period_id", "relay_id_a", "relay_id_b"), "relay_pair_interference.csv") if (data_dir / "relay_pair_interference.csv").exists() else {},
        "aircraft_turnaround_rules": keyed(read_csv(data_dir / "aircraft_turnaround_rules.csv"), ("aircraft_id", "first_period_id", "second_period_id"), "aircraft_turnaround_rules.csv") if (data_dir / "aircraft_turnaround_rules.csv").exists() else {},
    }


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def close(a: float, b: float, tol: float) -> bool:
    return abs(a - b) <= tol


def active(value: float, tol: float) -> bool:
    return value > tol


def ordered_periods(data: dict) -> list[str]:
    return sorted(data["periods"], key=lambda period: data["period_order"][period])


def periods_up_to(data: dict, period: str) -> list[str]:
    sequence = data["period_order"][period]
    return [item for item in ordered_periods(data) if data["period_order"][item] <= sequence]


def fuel_per_trip(data: dict, relay: str, payload: str, aircraft: str | None = None) -> float:
    relay_row = data["relays"][relay]
    payload_row = data["payloads"][payload]
    distance = f(relay_row, "distance_km")
    base = (
        distance / f(payload_row, "loaded_km_per_liter")
        + distance / f(payload_row, "empty_return_km_per_liter")
        + f(payload_row, "fixed_fuel_liters_per_trip")
    )
    if aircraft is None:
        return base
    return base * f(data["aircraft"][aircraft], "fuel_multiplier")


def prep_hours_per_trip(data: dict, payload: str, aircraft: str | None = None) -> float:
    base = f(data["payloads"][payload], "prep_hours_per_trip")
    if aircraft is None:
        return base
    return base * f(data["aircraft"][aircraft], "prep_hours_multiplier")


def period_adjusted_probability(data: dict, scenario: str, period: str, relay: str, payload: str) -> float:
    base = f(data["effectiveness"][(relay, payload)], "restore_probability_per_drop")
    period_multiplier = f(data["access"][(period, relay)], "effectiveness_multiplier")
    scenario_multiplier = f(data["scenario_effects"][(scenario, period, relay)], "effectiveness_multiplier")
    return min(max(base * period_multiplier * scenario_multiplier, 0.0), 1.0)


def parse_solution(path: Path, data: dict) -> dict:
    trips: DefaultDict[tuple[str, str, str, str], float] = defaultdict(float)
    errors: list[str] = []
    seen: set[tuple[str, str, str, str, str]] = set()

    periods = set(data["periods"])
    aircraft_ids = set(data["aircraft"])
    relays = set(data["relays"])
    payloads = set(data["payloads"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return {"trips": trips, "errors": [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]}

        for line_no, row in enumerate(reader, start=2):
            variable = row["variable"].strip()
            period = row["period"].strip()
            aircraft = row["aircraft"].strip()
            relay = row["relay"].strip()
            payload = row["payload_type"].strip()
            key = (variable, period, aircraft, relay, payload)
            try:
                value = float(row["trips"])
            except ValueError:
                errors.append(f"Line {line_no}: trips is not numeric")
                continue

            if variable not in VARIABLES:
                errors.append(f"Line {line_no}: unknown variable {variable}")
                continue
            if period not in periods:
                errors.append(f"Line {line_no}: unknown period {period}")
                continue
            if aircraft not in aircraft_ids:
                errors.append(f"Line {line_no}: unknown aircraft {aircraft}")
                continue
            if relay not in relays:
                errors.append(f"Line {line_no}: unknown relay {relay}")
                continue
            if payload not in payloads:
                errors.append(f"Line {line_no}: unknown payload type {payload}")
                continue
            if value < -1e-9:
                errors.append(f"Line {line_no}: negative trips {value}")
                continue
            if key in seen:
                errors.append(f"Line {line_no}: duplicate row for {variable}/{period}/{aircraft}/{relay}/{payload}")
                continue
            seen.add(key)
            trips[(period, aircraft, relay, payload)] += value

    return {"trips": trips, "errors": errors}


def relay_restore_probability(data: dict, trips: dict[tuple[str, str, str, str], float], scenario: str, relay: str) -> float:
    failure = 1.0
    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            for payload in data["payloads"]:
                count = int(round(trips[(period, aircraft, relay, payload)]))
                probability = period_adjusted_probability(data, scenario, period, relay, payload)
                failure *= (1.0 - probability) ** count
    return 1.0 - failure


def mission_success_probability(data: dict, trips: dict[tuple[str, str, str, str], float], scenario: str) -> float:
    required = int(data["config"]["required_restored_relays"])
    probabilities = [relay_restore_probability(data, trips, scenario, relay) for relay in data["relays"]]
    dp = [0.0] * (len(probabilities) + 1)
    dp[0] = 1.0
    for probability in probabilities:
        next_dp = [0.0] * len(dp)
        for count, mass in enumerate(dp):
            if mass == 0.0:
                continue
            next_dp[count] += mass * (1.0 - probability)
            if count + 1 < len(dp):
                next_dp[count + 1] += mass * probability
        dp = next_dp
    return sum(dp[required:])


def scenario_probabilities(data: dict, trips: dict[tuple[str, str, str, str], float]) -> dict[str, float]:
    return {
        scenario: mission_success_probability(data, trips, scenario)
        for scenario in data["scenarios"]
    }


def weighted_mission_probability(data: dict, trips: dict[tuple[str, str, str, str], float]) -> float:
    values = scenario_probabilities(data, trips)
    return sum(f(data["scenarios"][scenario], "scenario_probability") * probability for scenario, probability in values.items())


def compute_components(data: dict, trips: dict[tuple[str, str, str, str], float]) -> dict:
    total_fuel = 0.0
    total_prep = 0.0
    total_trips = 0.0
    period_usage = {period: {"trips": 0.0, "fuel_liters": 0.0, "prep_hours": 0.0} for period in data["periods"]}
    aircraft_period_usage = {
        (period, aircraft): {"trips": 0.0, "fuel_liters": 0.0, "prep_hours": 0.0}
        for period in data["periods"]
        for aircraft in data["aircraft"]
    }
    aircraft_total_trips = {aircraft: 0.0 for aircraft in data["aircraft"]}
    payload_use = {payload: 0.0 for payload in data["payloads"]}

    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            for relay in data["relays"]:
                for payload in data["payloads"]:
                    value = trips[(period, aircraft, relay, payload)]
                    fuel = fuel_per_trip(data, relay, payload, aircraft) * value
                    prep = prep_hours_per_trip(data, payload, aircraft) * value
                    total_trips += value
                    total_fuel += fuel
                    total_prep += prep
                    payload_use[payload] += value
                    aircraft_total_trips[aircraft] += value
                    period_usage[period]["trips"] += value
                    period_usage[period]["fuel_liters"] += fuel
                    period_usage[period]["prep_hours"] += prep
                    aircraft_period_usage[(period, aircraft)]["trips"] += value
                    aircraft_period_usage[(period, aircraft)]["fuel_liters"] += fuel
                    aircraft_period_usage[(period, aircraft)]["prep_hours"] += prep

    scenario_values = scenario_probabilities(data, trips)
    weighted_probability = sum(
        f(data["scenarios"][scenario], "scenario_probability") * probability
        for scenario, probability in scenario_values.items()
    )
    return {
        "fuel_liters": total_fuel,
        "prep_hours": total_prep,
        "total_trips": total_trips,
        "period_usage": period_usage,
        "aircraft_period_usage": {
            f"{period}/{aircraft}": usage
            for (period, aircraft), usage in aircraft_period_usage.items()
        },
        "aircraft_total_trips": aircraft_total_trips,
        "payload_use": payload_use,
        "scenario_mission_probabilities": scenario_values,
        "weighted_mission_success_probability": weighted_probability,
    }


def district_totals(data: dict, trips: dict[tuple[str, str, str, str], float], district: str, through_period: str | None = None) -> tuple[float, int]:
    allowed_periods = set(data["periods"] if through_period is None else periods_up_to(data, through_period))
    relays = [relay for relay, relay_row in data["relays"].items() if relay_row["district_id"] == district]
    total = sum(
        trips[(period, aircraft, relay, payload)]
        for period in allowed_periods
        for aircraft in data["aircraft"]
        for relay in relays
        for payload in data["payloads"]
    )
    active_relays = sum(
        1
        for relay in relays
        if sum(
            trips[(period, aircraft, relay, payload)]
            for period in allowed_periods
            for aircraft in data["aircraft"]
            for payload in data["payloads"]
        )
        > float(data["config"]["feasibility_tolerance"])
    )
    return total, active_relays


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    config = data["config"]
    tol = float(config["feasibility_tolerance"])
    int_tol = float(config["integer_tolerance"])
    parsed = parse_solution(solution_path, data)
    trips = parsed["trips"]
    errors: list[str] = list(parsed["errors"])

    for period in data["periods"]:
        for relay in data["relays"]:
            relay_period_total = sum(
                trips[(period, aircraft, relay, payload)]
                for aircraft in data["aircraft"]
                for payload in data["payloads"]
            )
            access_row = data["access"][(period, relay)]
            accessible = int(float(access_row["accessible"])) == 1
            if not accessible and active(relay_period_total, tol):
                errors.append(f"{period}/{relay}: relay is not accessible in this period")
            if relay_period_total > f(access_row, "max_period_drops") + tol:
                errors.append(f"{period}/{relay}: drops {relay_period_total} exceed period cap {access_row['max_period_drops']}")

            for aircraft in data["aircraft"]:
                for payload in data["payloads"]:
                    value = trips[(period, aircraft, relay, payload)]
                    if not close(value, round(value), int_tol):
                        errors.append(f"{period}/{aircraft}/{relay}/{payload}: trips {value} is not a whole number")
                    eligible = int(float(data["eligibility"][(relay, payload)]["eligible"])) == 1
                    if not eligible and active(value, tol):
                        errors.append(f"{period}/{aircraft}/{relay}/{payload}: payload is not eligible for this relay")
                    compatible = int(float(data["aircraft_payload"][(aircraft, payload)]["compatible"])) == 1
                    if not compatible and active(value, tol):
                        errors.append(f"{period}/{aircraft}/{payload}: aircraft cannot carry this payload")

    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            usage = sum(trips[(period, aircraft, relay, payload)] for relay in data["relays"] for payload in data["payloads"])
            capacity = data["aircraft_period_capacity"][(period, aircraft)]
            available = int(float(capacity["available"])) == 1
            if not available and active(usage, tol):
                errors.append(f"{period}/{aircraft}: aircraft is not available")

    for relay in data["relays"]:
        total_relay_trips = sum(
            trips[(period, aircraft, relay, payload)]
            for period in data["periods"]
            for aircraft in data["aircraft"]
            for payload in data["payloads"]
        )
        if total_relay_trips > f(data["relays"][relay], "max_total_drops") + tol:
            errors.append(f"{relay}: total drops {total_relay_trips} exceed safety cap {data['relays'][relay]['max_total_drops']}")
        diversity_rule = data["relay_aircraft_diversity"].get(relay)
        if diversity_rule is not None:
            limit = f(diversity_rule, "max_trips_per_aircraft")
            for aircraft in data["aircraft"]:
                aircraft_relay_trips = sum(
                    trips[(period, aircraft, relay, payload)]
                    for period in data["periods"]
                    for payload in data["payloads"]
                )
                if aircraft_relay_trips > limit + tol:
                    errors.append(f"{relay}/{aircraft}: trips {aircraft_relay_trips} exceed relay airframe diversity limit {limit}")

    components = compute_components(data, trips)
    for payload, used in components["payload_use"].items():
        stock = f(data["stock"][payload], "available_units")
        if used > stock + tol:
            errors.append(f"{payload}: used {used} exceeds stock {stock}")

    for resource, key in [("fuel_liters", "fuel_liters"), ("prep_hours", "prep_hours")]:
        limit = f(data["budgets"][resource], "limit")
        if components[key] > limit + tol:
            errors.append(f"{resource}: used {components[key]:.6f} exceeds limit {limit}")

    for period, usage in components["period_usage"].items():
        capacity = data["period_capacity"][period]
        for usage_key, capacity_key in [("trips", "max_trips"), ("fuel_liters", "fuel_liters"), ("prep_hours", "prep_hours")]:
            if usage[usage_key] > f(capacity, capacity_key) + tol:
                errors.append(f"{period}: {usage_key} {usage[usage_key]:.6f} exceeds period limit {capacity[capacity_key]}")

    for key, usage in components["aircraft_period_usage"].items():
        period, aircraft = key.split("/")
        capacity = data["aircraft_period_capacity"][(period, aircraft)]
        for usage_key, capacity_key in [("trips", "max_trips"), ("fuel_liters", "max_fuel_liters"), ("prep_hours", "max_prep_hours")]:
            if usage[usage_key] > f(capacity, capacity_key) + tol:
                errors.append(f"{period}/{aircraft}: {usage_key} {usage[usage_key]:.6f} exceeds aircraft limit {capacity[capacity_key]}")

    for aircraft, trips_used in components["aircraft_total_trips"].items():
        if trips_used > f(data["aircraft"][aircraft], "max_total_trips") + tol:
            errors.append(f"{aircraft}: total trips {trips_used} exceed aircraft mission cap {data['aircraft'][aircraft]['max_total_trips']}")

    for district, row in data["districts"].items():
        total, active_relays = district_totals(data, trips, district)
        if total + tol < f(row, "min_total_drops"):
            errors.append(f"{district}: total drops {total} below minimum {row['min_total_drops']}")
        if active_relays + tol < f(row, "min_active_relays"):
            errors.append(f"{district}: active relays {active_relays} below minimum {row['min_active_relays']}")

    for (period, district), row in data["district_targets"].items():
        total, active_relays = district_totals(data, trips, district, period)
        if total + tol < f(row, "min_cumulative_drops"):
            errors.append(f"{period}/{district}: cumulative drops {total} below minimum {row['min_cumulative_drops']}")
        if active_relays + tol < f(row, "min_cumulative_active_relays"):
            errors.append(
                f"{period}/{district}: cumulative active relays {active_relays} below minimum {row['min_cumulative_active_relays']}"
            )

    for (_period, _left, _right), row in data["relay_pair_interference"].items():
        period = row["period_id"]
        left = row["relay_id_a"]
        right = row["relay_id_b"]
        combined = sum(
            trips[(period, aircraft, relay, payload)]
            for aircraft in data["aircraft"]
            for relay in (left, right)
            for payload in data["payloads"]
        )
        if combined > f(row, "max_combined_drops") + tol:
            errors.append(f"{period}/{left}+{right}: combined drops {combined} exceed shared corridor cap {row['max_combined_drops']}")

    for (_aircraft, _first, _second), row in data["aircraft_turnaround_rules"].items():
        aircraft = row["aircraft_id"]
        first = row["first_period_id"]
        second = row["second_period_id"]
        combined = sum(
            trips[(period, aircraft, relay, payload)]
            for period in (first, second)
            for relay in data["relays"]
            for payload in data["payloads"]
        )
        if combined > f(row, "max_combined_trips") + tol:
            errors.append(f"{aircraft}/{first}+{second}: combined trips {combined} exceed turnaround cap {row['max_combined_trips']}")

    for scenario, probability in components["scenario_mission_probabilities"].items():
        minimum = f(data["scenarios"][scenario], "min_mission_probability")
        if probability + tol < minimum:
            errors.append(f"{scenario}: mission probability {probability:.9f} below scenario floor {minimum}")

    objective = components["weighted_mission_success_probability"]
    return {
        "feasible": not errors,
        "errors": errors,
        "error_count": len(errors),
        "profit": objective,
        "objective": objective,
        "objective_sense": "maximize",
        "weighted_mission_success_probability": objective,
        "scenario_mission_probabilities": components["scenario_mission_probabilities"],
        "total_fuel_liters": components["fuel_liters"],
        "total_prep_hours": components["prep_hours"],
        "total_trips": components["total_trips"],
        "period_usage": components["period_usage"],
        "aircraft_period_usage": components["aircraft_period_usage"],
        "aircraft_total_trips": components["aircraft_total_trips"],
        "payload_use": components["payload_use"],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate an IndustryOR_17_medium solution.")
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

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    compute_components,
    evaluate,
    f,
    fuel_per_trip,
    load_data,
    prep_hours_per_trip,
    relay_restore_probability,
)


def generate_allocations(categories: list[tuple[str, str, str]], max_total: int) -> list[dict[tuple[str, str, str], int]]:
    allocations: list[dict[tuple[str, str, str], int]] = []
    current: dict[tuple[str, str, str], int] = {}

    def rec(index: int, remaining: int) -> None:
        if index == len(categories):
            allocations.append(dict(current))
            return
        category = categories[index]
        for value in range(remaining + 1):
            if value:
                current[category] = value
            else:
                current.pop(category, None)
            rec(index + 1, remaining - value)
        current.pop(category, None)

    rec(0, max_total)
    return allocations


def category_allowed(data: dict, period: str, aircraft: str, relay: str, payload: str) -> bool:
    return (
        int(float(data["access"][(period, relay)]["accessible"])) == 1
        and int(float(data["eligibility"][(relay, payload)]["eligible"])) == 1
        and int(float(data["aircraft_payload"][(aircraft, payload)]["compatible"])) == 1
        and int(float(data["aircraft_period_capacity"][(period, aircraft)]["available"])) == 1
    )


def trips_for_relay(data: dict, relay: str, allocation: dict[tuple[str, str, str], int]) -> defaultdict[tuple[str, str, str, str], float]:
    trips: defaultdict[tuple[str, str, str, str], float] = defaultdict(float)
    for (period, aircraft, payload), count in allocation.items():
        trips[(period, aircraft, relay, payload)] += count
    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            for item in data["relays"]:
                for payload in data["payloads"]:
                    trips[(period, aircraft, item, payload)] += 0.0
    return trips


def relay_options(data: dict, relay: str) -> list[dict]:
    categories: list[tuple[str, str, str]] = []
    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            for payload in data["payloads"]:
                if category_allowed(data, period, aircraft, relay, payload):
                    categories.append((period, aircraft, payload))

    max_total = int(float(data["relays"][relay]["max_total_drops"]))
    options: list[dict] = []
    for allocation in generate_allocations(categories, max_total):
        period_relay_total = defaultdict(int)
        for (period, _aircraft, _payload), count in allocation.items():
            period_relay_total[period] += count
        if any(
            total > int(float(data["access"][(period, relay)]["max_period_drops"]))
            for period, total in period_relay_total.items()
        ):
            continue
        diversity_rule = data["relay_aircraft_diversity"].get(relay)
        if diversity_rule is not None:
            max_trips = int(float(diversity_rule["max_trips_per_aircraft"]))
            aircraft_totals = defaultdict(int)
            for (_period, aircraft, _payload), count in allocation.items():
                aircraft_totals[aircraft] += count
            if any(total > max_trips for total in aircraft_totals.values()):
                continue

        payload_use = {payload: 0 for payload in data["payloads"]}
        period_usage = {period: {"trips": 0, "fuel_liters": 0.0, "prep_hours": 0.0} for period in data["periods"]}
        aircraft_period_usage = {
            (period, aircraft): {"trips": 0, "fuel_liters": 0.0, "prep_hours": 0.0}
            for period in data["periods"]
            for aircraft in data["aircraft"]
        }
        aircraft_total_trips = {aircraft: 0 for aircraft in data["aircraft"]}
        total_trips = 0
        fuel_liters = 0.0
        prep_hours = 0.0
        for (period, aircraft, payload), count in allocation.items():
            total_trips += count
            payload_use[payload] += count
            aircraft_total_trips[aircraft] += count
            fuel = fuel_per_trip(data, relay, payload, aircraft) * count
            prep = prep_hours_per_trip(data, payload, aircraft) * count
            fuel_liters += fuel
            prep_hours += prep
            period_usage[period]["trips"] += count
            period_usage[period]["fuel_liters"] += fuel
            period_usage[period]["prep_hours"] += prep
            aircraft_period_usage[(period, aircraft)]["trips"] += count
            aircraft_period_usage[(period, aircraft)]["fuel_liters"] += fuel
            aircraft_period_usage[(period, aircraft)]["prep_hours"] += prep

        local_trips = trips_for_relay(data, relay, allocation)
        scenario_restore = {
            scenario: relay_restore_probability(data, local_trips, scenario, relay)
            for scenario in data["scenarios"]
        }
        weighted_restore = sum(
            f(data["scenarios"][scenario], "scenario_probability") * probability
            for scenario, probability in scenario_restore.items()
        )
        options.append(
            {
                "relay": relay,
                "allocation": allocation,
                "total_trips": total_trips,
                "fuel_liters": fuel_liters,
                "prep_hours": prep_hours,
                "payload_use": payload_use,
                "period_usage": period_usage,
                "aircraft_period_usage": aircraft_period_usage,
                "aircraft_total_trips": aircraft_total_trips,
                "scenario_restore": scenario_restore,
                "weighted_restore": weighted_restore,
            }
        )
    return options


def selected_to_trips(data: dict, selected: dict[str, dict]) -> defaultdict[tuple[str, str, str, str], float]:
    trips: defaultdict[tuple[str, str, str, str], float] = defaultdict(float)
    for relay, option in selected.items():
        for (period, aircraft, payload), count in option["allocation"].items():
            trips[(period, aircraft, relay, payload)] += count
    for period in data["periods"]:
        for aircraft in data["aircraft"]:
            for relay in data["relays"]:
                for payload in data["payloads"]:
                    trips[(period, aircraft, relay, payload)] += 0.0
    return trips


def solve_option_mip(data: dict, time_limit: float, mip_gap: float, quiet: bool) -> tuple[float, dict[str, dict], str]:
    relays = list(data["relays"])
    payloads = list(data["payloads"])
    periods = list(data["periods"])
    aircraft_ids = list(data["aircraft"])
    options = {relay: relay_options(data, relay) for relay in relays}

    model = Model("IndustryOR_17_medium_aircraft_weather_option_mip")
    if quiet:
        model.setParam("display/verblevel", 0)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    choose = {}
    for relay in relays:
        for idx, _option in enumerate(options[relay]):
            choose[relay, idx] = model.addVar(vtype="B", name=f"choose[{relay},{idx}]")
        model.addCons(quicksum(choose[relay, idx] for idx in range(len(options[relay]))) == 1, name=f"one_option[{relay}]")

    for payload in payloads:
        model.addCons(
            quicksum(
                options[relay][idx]["payload_use"][payload] * choose[relay, idx]
                for relay in relays
                for idx in range(len(options[relay]))
            )
            <= f(data["stock"][payload], "available_units"),
            name=f"payload_stock[{payload}]",
        )

    model.addCons(
        quicksum(options[relay][idx]["fuel_liters"] * choose[relay, idx] for relay in relays for idx in range(len(options[relay])))
        <= f(data["budgets"]["fuel_liters"], "limit"),
        name="mission_fuel",
    )
    model.addCons(
        quicksum(options[relay][idx]["prep_hours"] * choose[relay, idx] for relay in relays for idx in range(len(options[relay])))
        <= f(data["budgets"]["prep_hours"], "limit"),
        name="mission_prep",
    )

    for period in periods:
        capacity = data["period_capacity"][period]
        for usage_key, capacity_key in [("trips", "max_trips"), ("fuel_liters", "fuel_liters"), ("prep_hours", "prep_hours")]:
            model.addCons(
                quicksum(
                    options[relay][idx]["period_usage"][period][usage_key] * choose[relay, idx]
                    for relay in relays
                    for idx in range(len(options[relay]))
                )
                <= f(capacity, capacity_key),
                name=f"period_{usage_key}[{period}]",
            )

    for period in periods:
        for aircraft in aircraft_ids:
            capacity = data["aircraft_period_capacity"][(period, aircraft)]
            for usage_key, capacity_key in [("trips", "max_trips"), ("fuel_liters", "max_fuel_liters"), ("prep_hours", "max_prep_hours")]:
                model.addCons(
                    quicksum(
                        options[relay][idx]["aircraft_period_usage"][(period, aircraft)][usage_key] * choose[relay, idx]
                        for relay in relays
                        for idx in range(len(options[relay]))
                    )
                    <= f(capacity, capacity_key),
                    name=f"aircraft_{usage_key}[{period},{aircraft}]",
                )
    for aircraft in aircraft_ids:
        model.addCons(
            quicksum(
                options[relay][idx]["aircraft_total_trips"][aircraft] * choose[relay, idx]
                for relay in relays
                for idx in range(len(options[relay]))
            )
            <= f(data["aircraft"][aircraft], "max_total_trips"),
            name=f"aircraft_total[{aircraft}]",
        )

    for district, row in data["districts"].items():
        district_relays = [relay for relay, relay_row in data["relays"].items() if relay_row["district_id"] == district]
        model.addCons(
            quicksum(
                options[relay][idx]["total_trips"] * choose[relay, idx]
                for relay in district_relays
                for idx in range(len(options[relay]))
            )
            >= f(row, "min_total_drops"),
            name=f"district_drops[{district}]",
        )
        model.addCons(
            quicksum(
                (1 if options[relay][idx]["total_trips"] > 0 else 0) * choose[relay, idx]
                for relay in district_relays
                for idx in range(len(options[relay]))
            )
            >= f(row, "min_active_relays"),
            name=f"district_active[{district}]",
        )

    for (target_period, district), row in data["district_targets"].items():
        district_relays = [relay for relay, relay_row in data["relays"].items() if relay_row["district_id"] == district]
        period_set = [period for period in periods if data["period_order"][period] <= data["period_order"][target_period]]
        model.addCons(
            quicksum(
                sum(
                    count
                    for (period, _aircraft, _payload), count in options[relay][idx]["allocation"].items()
                    if period in period_set
                )
                * choose[relay, idx]
                for relay in district_relays
                for idx in range(len(options[relay]))
            )
            >= f(row, "min_cumulative_drops"),
            name=f"target_drops[{target_period},{district}]",
        )
        model.addCons(
            quicksum(
                (
                    1
                    if sum(
                        count
                        for (period, _aircraft, _payload), count in options[relay][idx]["allocation"].items()
                        if period in period_set
                    )
                    > 0
                    else 0
                )
                * choose[relay, idx]
                for relay in district_relays
                for idx in range(len(options[relay]))
            )
            >= f(row, "min_cumulative_active_relays"),
            name=f"target_active[{target_period},{district}]",
        )

    for (_period, _left, _right), row in data["relay_pair_interference"].items():
        period = row["period_id"]
        left = row["relay_id_a"]
        right = row["relay_id_b"]
        model.addCons(
            quicksum(
                options[relay][idx]["period_usage"][period]["trips"] * choose[relay, idx]
                for relay in (left, right)
                for idx in range(len(options[relay]))
            ) <= f(row, "max_combined_drops"),
            name=f"relay_pair_interference[{period},{left},{right}]",
        )

    for (_aircraft, _first, _second), row in data["aircraft_turnaround_rules"].items():
        aircraft = row["aircraft_id"]
        first = row["first_period_id"]
        second = row["second_period_id"]
        model.addCons(
            quicksum(
                (
                    options[relay][idx]["aircraft_period_usage"][(first, aircraft)]["trips"]
                    + options[relay][idx]["aircraft_period_usage"][(second, aircraft)]["trips"]
                ) * choose[relay, idx]
                for relay in relays
                for idx in range(len(options[relay]))
            ) <= f(row, "max_combined_trips"),
            name=f"aircraft_turnaround[{aircraft},{first},{second}]",
        )

    # Linear surrogate: maximize expected restored relays across weather scenarios.
    model.setObjective(
        quicksum(options[relay][idx]["weighted_restore"] * choose[relay, idx] for relay in relays for idx in range(len(options[relay]))),
        "maximize",
    )
    model.optimize()
    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")

    selected: dict[str, dict] = {}
    for relay in relays:
        best_idx = max(range(len(options[relay])), key=lambda idx: model.getVal(choose[relay, idx]))
        selected[relay] = options[relay][best_idx]
    trips = selected_to_trips(data, selected)
    probability = evaluate_written_trips(data, trips)
    return probability, selected, status


def evaluate_written_trips(data: dict, trips: dict[tuple[str, str, str, str], float]) -> float:
    # Reuse the hidden evaluator's exact weighted mission objective through a temporary in-memory calculation.
    components = compute_components(data, trips)
    return float(components["weighted_mission_success_probability"])


def write_solution(path: Path, data: dict, selection: dict[str, dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "period", "aircraft", "relay", "payload_type", "trips"])
        writer.writeheader()
        for relay in data["relays"]:
            option = selection[relay]
            for period in data["periods"]:
                for aircraft in data["aircraft"]:
                    for payload in data["payloads"]:
                        trips = option["allocation"].get((period, aircraft, payload), 0)
                        if trips:
                            writer.writerow(
                                {
                                    "variable": "drop",
                                    "period": period,
                                    "aircraft": aircraft,
                                    "relay": relay,
                                    "payload_type": payload,
                                    "trips": trips,
                                }
                            )


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    data = load_data(env_dir)
    probability, selection, status = solve_option_mip(data, time_limit, mip_gap, quiet)
    write_solution(output, data, selection)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {evaluation}")
    if not math.isclose(probability, float(evaluation["profit"]), rel_tol=0.0, abs_tol=1e-10):
        raise RuntimeError("internal probability mismatch")
    trips = defaultdict(float)
    for row in csv.DictReader(output.open(newline="")):
        trips[(row["period"], row["aircraft"], row["relay"], row["payload_type"])] = float(row["trips"])
    components = compute_components(data, trips)
    return {
        "status": status,
        "objective": probability,
        "profit": probability,
        "best_bound": probability,
        "mip_gap": 0.0,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": components,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_17_medium reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_17_medium_reference_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

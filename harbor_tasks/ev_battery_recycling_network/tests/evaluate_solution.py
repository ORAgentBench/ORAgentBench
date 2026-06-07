#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "ev_battery_recycling_network"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")

SOLUTION_COLUMNS = ["record_type", "stage", "origin_id", "destination_id", "market_id", "chemistry", "quantity"]
CHEMISTRIES = ("lfp", "nmc")
FLOW_STAGES = {"market_to_hub", "hub_to_test", "test_to_outlet"}
OPEN_STAGES = {"collection_hub", "testing_center"}
HIGH_VALUE_OUTLETS = {"remanufacturing", "second_life"}
RECYCLING_OUTLETS = {"recycler"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def keyed(rows: list[dict[str, str]], key: str, table_name: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row[key].strip()
        if value in result:
            raise ValueError(f"{table_name}: duplicate key {value}")
        result[value] = row
    return result


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def b(row: dict[str, str], key: str) -> bool:
    return str(row[key]).strip() in {"1", "true", "True", "yes", "YES"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    markets = keyed(read_csv(data_dir / "markets.csv"), "market_id", "markets.csv")
    hubs = keyed(read_csv(data_dir / "collection_hubs.csv"), "hub_id", "collection_hubs.csv")
    tests = keyed(read_csv(data_dir / "testing_centers.csv"), "test_id", "testing_centers.csv")
    outlets = keyed(read_csv(data_dir / "outlets.csv"), "outlet_id", "outlets.csv")
    policies = keyed(read_csv(data_dir / "policy_rules.csv"), "chemistry", "policy_rules.csv")
    lanes = keyed(read_csv(data_dir / "lanes.csv"), "lane_id", "lanes.csv")
    lane_by_tuple = {}
    for lane_id, lane in lanes.items():
        key = (lane["stage"], lane["from_id"], lane["to_id"])
        if key in lane_by_tuple:
            raise ValueError(f"lanes.csv: duplicate stage/from/to tuple {key}")
        lane_by_tuple[key] = {**lane, "lane_id": lane_id}
    return {
        "config": config,
        "markets": markets,
        "hubs": hubs,
        "tests": tests,
        "outlets": outlets,
        "policies": policies,
        "lanes": lanes,
        "lane_by_tuple": lane_by_tuple,
    }


def demand(markets: dict[str, dict[str, str]], market_id: str, chemistry: str) -> float:
    return f(markets[market_id], f"{chemistry}_packs")


def blank(value: str | None) -> bool:
    return value is None or value.strip() == ""


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[set[str], set[str], dict[tuple[str, str, str, str, str], float], list[str]]:
    errors: list[str] = []
    open_hubs: set[str] = set()
    open_tests: set[str] = set()
    flows: dict[tuple[str, str, str, str, str], float] = defaultdict(float)
    seen_open: set[tuple[str, str]] = set()
    seen_flow: set[tuple[str, str, str, str, str]] = set()
    valid_markets = set(data["markets"])

    with path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return open_hubs, open_tests, flows, [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if any(row.get(column) is None for column in SOLUTION_COLUMNS):
                errors.append(f"Line {line_no}: row must have exactly {len(SOLUTION_COLUMNS)} columns")
                continue
            record_type = row["record_type"].strip()
            stage = row["stage"].strip()
            origin = row["origin_id"].strip()
            destination = row["destination_id"].strip()
            market = row["market_id"].strip()
            chemistry = row["chemistry"].strip()
            try:
                quantity = float(row["quantity"])
            except ValueError:
                errors.append(f"Line {line_no}: quantity must be numeric")
                continue
            if not math.isfinite(quantity):
                errors.append(f"Line {line_no}: quantity must be finite")
                continue
            if quantity < -1e-9:
                errors.append(f"Line {line_no}: quantity may not be negative")
                continue

            if record_type == "open":
                if stage not in OPEN_STAGES:
                    errors.append(f"Line {line_no}: invalid open stage {stage}")
                    continue
                if not blank(destination) or not blank(market) or not blank(chemistry):
                    errors.append(f"Line {line_no}: open rows must leave destination_id, market_id, and chemistry blank")
                    continue
                if abs(quantity - 1.0) > 1e-6:
                    errors.append(f"Line {line_no}: open row quantity must be 1")
                    continue
                if stage == "collection_hub":
                    if origin not in data["hubs"]:
                        errors.append(f"Line {line_no}: unknown collection hub {origin}")
                        continue
                    key = (stage, origin)
                    if key in seen_open:
                        errors.append(f"Line {line_no}: duplicate open row for {origin}")
                        continue
                    seen_open.add(key)
                    open_hubs.add(origin)
                else:
                    if origin not in data["tests"]:
                        errors.append(f"Line {line_no}: unknown testing center {origin}")
                        continue
                    key = (stage, origin)
                    if key in seen_open:
                        errors.append(f"Line {line_no}: duplicate open row for {origin}")
                        continue
                    seen_open.add(key)
                    open_tests.add(origin)
                continue

            if record_type != "flow":
                errors.append(f"Line {line_no}: unknown record_type {record_type}")
                continue
            if stage not in FLOW_STAGES:
                errors.append(f"Line {line_no}: invalid flow stage {stage}")
                continue
            if market not in valid_markets:
                errors.append(f"Line {line_no}: unknown market_id {market}")
                continue
            if chemistry not in CHEMISTRIES:
                errors.append(f"Line {line_no}: chemistry must be lfp or nmc")
                continue
            if quantity <= 1e-9:
                continue

            if stage == "market_to_hub":
                if origin != market:
                    errors.append(f"Line {line_no}: market_to_hub origin_id must match market_id")
                    continue
                if destination not in data["hubs"]:
                    errors.append(f"Line {line_no}: unknown collection hub {destination}")
                    continue
            elif stage == "hub_to_test":
                if origin not in data["hubs"]:
                    errors.append(f"Line {line_no}: unknown collection hub {origin}")
                    continue
                if destination not in data["tests"]:
                    errors.append(f"Line {line_no}: unknown testing center {destination}")
                    continue
            else:
                if origin not in data["tests"]:
                    errors.append(f"Line {line_no}: unknown testing center {origin}")
                    continue
                if destination not in data["outlets"]:
                    errors.append(f"Line {line_no}: unknown outlet {destination}")
                    continue

            lane = data["lane_by_tuple"].get((stage, origin, destination))
            if lane is None:
                errors.append(f"Line {line_no}: no public lane for {stage} {origin}->{destination}")
                continue
            if not b(lane, f"{chemistry}_allowed"):
                errors.append(f"Line {line_no}: lane {lane['lane_id']} does not allow {chemistry}")
                continue
            key = (stage, origin, destination, market, chemistry)
            if key in seen_flow:
                errors.append(f"Line {line_no}: duplicate flow row {key}")
                continue
            seen_flow.add(key)
            flows[key] += quantity
    return open_hubs, open_tests, dict(flows), errors


def add_flow(bucket: dict[tuple, float], key: tuple, value: float) -> None:
    bucket[key] = bucket.get(key, 0.0) + value


def compute_costs_and_checks(
    data: dict[str, Any],
    open_hubs: set[str],
    open_tests: set[str],
    flows: dict[tuple[str, str, str, str, str], float],
) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    tol = float(data["config"].get("feasibility_tolerance", 1e-6))
    markets = data["markets"]
    hubs = data["hubs"]
    tests = data["tests"]
    outlets = data["outlets"]
    policies = data["policies"]
    lane_by_tuple = data["lane_by_tuple"]

    market_to_hub: dict[tuple[str, str, str], float] = defaultdict(float)
    hub_to_test: dict[tuple[str, str, str, str], float] = defaultdict(float)
    test_to_outlet: dict[tuple[str, str, str, str], float] = defaultdict(float)
    lane_use: dict[str, float] = defaultdict(float)
    hub_throughput: dict[str, float] = defaultdict(float)
    test_throughput: dict[str, float] = defaultdict(float)
    outlet_throughput: dict[str, float] = defaultdict(float)
    audited_by_market: dict[str, float] = defaultdict(float)
    total_by_chem: dict[str, float] = {chem: sum(demand(markets, m, chem) for m in markets) for chem in CHEMISTRIES}
    high_value_by_market_chem: dict[tuple[str, str], float] = defaultdict(float)
    high_value_by_chem: dict[str, float] = defaultdict(float)
    second_life_by_chem: dict[str, float] = defaultdict(float)
    recycle_by_chem: dict[str, float] = defaultdict(float)
    hydromet_by_chem: dict[str, float] = defaultdict(float)
    pyromet_by_chem: dict[str, float] = defaultdict(float)
    disposal_by_chem: dict[str, float] = defaultdict(float)

    fixed_cost = sum(f(hubs[h], "fixed_cost") for h in open_hubs) + sum(f(tests[t], "fixed_cost") for t in open_tests)
    fixed_emissions = sum(f(hubs[h], "fixed_emission_kg") for h in open_hubs) + sum(f(tests[t], "fixed_emission_kg") for t in open_tests)
    transport_cost = 0.0
    transport_emissions = 0.0
    handling_cost = 0.0
    handling_emissions = 0.0
    testing_cost = 0.0
    testing_emissions = 0.0
    processing_cost = 0.0
    processing_emissions = 0.0
    recovered_value = 0.0

    for (stage, origin, destination, market, chemistry), quantity in flows.items():
        lane = lane_by_tuple[(stage, origin, destination)]
        lane_use[lane["lane_id"]] += quantity
        transport_cost += quantity * f(lane, "distance_km") * f(lane, "cost_per_pack_km")
        transport_emissions += quantity * f(lane, "distance_km") * f(lane, "emission_kg_per_pack_km")
        if stage == "market_to_hub":
            add_flow(market_to_hub, (market, destination, chemistry), quantity)
            hub_throughput[destination] += quantity
            if destination not in open_hubs:
                errors.append(f"{stage} {origin}->{destination}: flow uses unopened collection hub {destination}")
            if chemistry == "nmc" and not b(hubs[destination], "nmc_certified"):
                errors.append(f"{stage} {origin}->{destination}: hub {destination} is not certified for NMC")
            handling_cost += quantity * f(hubs[destination], "handling_cost_per_pack")
            handling_emissions += quantity * f(hubs[destination], "handling_emission_kg_per_pack")
        elif stage == "hub_to_test":
            add_flow(hub_to_test, (market, origin, destination, chemistry), quantity)
            test_throughput[destination] += quantity
            if origin not in open_hubs:
                errors.append(f"{stage} {origin}->{destination}: flow leaves unopened collection hub {origin}")
            if destination not in open_tests:
                errors.append(f"{stage} {origin}->{destination}: flow uses unopened testing center {destination}")
            if b(tests[destination], "audit_upgrade"):
                audited_by_market[market] += quantity
            testing_cost += quantity * f(tests[destination], "test_cost_per_pack")
            testing_emissions += quantity * f(tests[destination], "test_emission_kg_per_pack")
        else:
            add_flow(test_to_outlet, (market, origin, destination, chemistry), quantity)
            outlet = outlets[destination]
            outlet_throughput[destination] += quantity
            if origin not in open_tests:
                errors.append(f"{stage} {origin}->{destination}: flow leaves unopened testing center {origin}")
            if not b(outlet, f"{chemistry}_allowed"):
                errors.append(f"{stage} {origin}->{destination}: outlet {destination} does not allow {chemistry}")
            if outlet["outlet_type"] == "remanufacturing":
                if not b(tests[origin], "reman_certified"):
                    errors.append(f"{stage} {origin}->{destination}: testing center {origin} is not remanufacturing certified")
                if f(markets[market], "traceability_score") < 0.74 and not b(tests[origin], "audit_upgrade"):
                    errors.append(f"{stage} {origin}->{destination}: low-traceability market {market} needs audit-upgrade testing before remanufacturing")
            if outlet["outlet_type"] in HIGH_VALUE_OUTLETS:
                high_value_by_market_chem[(market, chemistry)] += quantity
                high_value_by_chem[chemistry] += quantity
            if outlet["outlet_type"] == "second_life":
                second_life_by_chem[chemistry] += quantity
            if outlet["outlet_type"] in RECYCLING_OUTLETS:
                recycle_by_chem[chemistry] += quantity
                if outlet["technology"] == "hydromet":
                    hydromet_by_chem[chemistry] += quantity
                if outlet["technology"] == "pyromet":
                    pyromet_by_chem[chemistry] += quantity
            if outlet["outlet_type"] == "disposal":
                disposal_by_chem[chemistry] += quantity
            processing_cost += quantity * f(outlet, f"processing_cost_{chemistry}")
            processing_emissions += quantity * f(outlet, f"processing_emission_{chemistry}")
            recovered_value += quantity * f(outlet, f"recovered_value_{chemistry}")

    for lane_id, used in lane_use.items():
        capacity = f(data["lanes"][lane_id], "capacity_packs")
        if used > capacity + tol:
            errors.append(f"Lane {lane_id}: used {used:.6f} exceeds capacity {capacity:.6f}")

    for hub_id, row in hubs.items():
        used = hub_throughput.get(hub_id, 0.0)
        if used > f(row, "capacity_packs") + tol:
            errors.append(f"Collection hub {hub_id}: throughput {used:.6f} exceeds capacity")
        if hub_id in open_hubs and used + tol < f(row, "min_throughput_if_open"):
            errors.append(f"Collection hub {hub_id}: opened throughput {used:.6f} is below minimum")
        if hub_id not in open_hubs and used > tol:
            errors.append(f"Collection hub {hub_id}: closed but carries flow")

    for test_id, row in tests.items():
        used = test_throughput.get(test_id, 0.0)
        if used > f(row, "capacity_packs") + tol:
            errors.append(f"Testing center {test_id}: throughput {used:.6f} exceeds capacity")
        if test_id in open_tests and used + tol < f(row, "min_throughput_if_open"):
            errors.append(f"Testing center {test_id}: opened throughput {used:.6f} is below minimum")
        if test_id not in open_tests and used > tol:
            errors.append(f"Testing center {test_id}: closed but carries flow")

    for outlet_id, row in outlets.items():
        used = outlet_throughput.get(outlet_id, 0.0)
        if used > f(row, "capacity_packs") + tol:
            errors.append(f"Outlet {outlet_id}: throughput {used:.6f} exceeds capacity")

    for market_id in markets:
        total_market = sum(demand(markets, market_id, chem) for chem in CHEMISTRIES)
        min_audited = f(markets[market_id], "min_audited_test_share")
        if audited_by_market.get(market_id, 0.0) + tol < min_audited * total_market:
            errors.append(f"Market {market_id}: audited testing share is below required {min_audited:.3f}")
        for chemistry in CHEMISTRIES:
            supply = demand(markets, market_id, chemistry)
            shipped = sum(market_to_hub.get((market_id, hub, chemistry), 0.0) for hub in hubs)
            if abs(shipped - supply) > tol:
                errors.append(f"Market {market_id}/{chemistry}: shipped {shipped:.6f} must equal supply {supply:.6f}")
            damage_share = f(markets[market_id], f"damaged_{chemistry}_share")
            high_value_limit = (1.0 - damage_share) * supply
            high_value = high_value_by_market_chem.get((market_id, chemistry), 0.0)
            if high_value > high_value_limit + tol:
                errors.append(f"Market {market_id}/{chemistry}: high-value flow {high_value:.6f} exceeds damage-adjusted limit {high_value_limit:.6f}")

    for market_id in markets:
        for chemistry in CHEMISTRIES:
            for hub_id in hubs:
                inbound = market_to_hub.get((market_id, hub_id, chemistry), 0.0)
                outbound = sum(hub_to_test.get((market_id, hub_id, test_id, chemistry), 0.0) for test_id in tests)
                if abs(inbound - outbound) > tol:
                    errors.append(f"Hub balance {market_id}/{chemistry}/{hub_id}: inbound {inbound:.6f} != outbound {outbound:.6f}")
            for test_id in tests:
                inbound = sum(hub_to_test.get((market_id, hub_id, test_id, chemistry), 0.0) for hub_id in hubs)
                outbound = sum(test_to_outlet.get((market_id, test_id, outlet_id, chemistry), 0.0) for outlet_id in outlets)
                if abs(inbound - outbound) > tol:
                    errors.append(f"Test balance {market_id}/{chemistry}/{test_id}: inbound {inbound:.6f} != outbound {outbound:.6f}")

    for chemistry in CHEMISTRIES:
        total = total_by_chem[chemistry]
        policy = policies[chemistry]
        checks = [
            (high_value_by_chem[chemistry], f(policy, "min_high_value_share"), "high-value recovery"),
            (second_life_by_chem[chemistry], f(policy, "min_second_life_share"), "second-life recovery"),
            (recycle_by_chem[chemistry], f(policy, "min_recycle_share"), "recycling"),
        ]
        for value, share, label in checks:
            if value + tol < share * total:
                errors.append(f"{chemistry}: {label} volume {value:.6f} is below required share {share:.3f}")
        if disposal_by_chem[chemistry] > f(policy, "max_disposal_share") * total + tol:
            errors.append(f"{chemistry}: disposal volume {disposal_by_chem[chemistry]:.6f} exceeds policy ceiling")
        recycling = recycle_by_chem[chemistry]
        if recycling <= tol:
            errors.append(f"{chemistry}: recycling volume must be positive")
        else:
            hydro_share = hydromet_by_chem[chemistry] / recycling
            pyro_share = pyromet_by_chem[chemistry] / recycling
            if hydro_share + 1e-9 < f(policy, "min_hydromet_share_of_recycling"):
                errors.append(f"{chemistry}: hydromet share {hydro_share:.6f} is below required floor")
            if pyro_share > f(policy, "max_pyromet_share_of_recycling") + 1e-9:
                errors.append(f"{chemistry}: pyromet share {pyro_share:.6f} exceeds policy ceiling")

    total_emissions = fixed_emissions + transport_emissions + handling_emissions + testing_emissions + processing_emissions
    if total_emissions > float(data["config"]["carbon_cap_kg"]) + tol:
        errors.append(f"Carbon emissions {total_emissions:.6f} exceed cap {float(data['config']['carbon_cap_kg']):.6f}")
    carbon_cost = total_emissions * float(data["config"]["carbon_price_per_kg"])
    total_cost = fixed_cost + transport_cost + handling_cost + testing_cost + processing_cost + carbon_cost - recovered_value

    diagnostics = {
        "total_cost": total_cost,
        "fixed_cost": fixed_cost,
        "transport_cost": transport_cost,
        "handling_cost": handling_cost,
        "testing_cost": testing_cost,
        "processing_cost": processing_cost,
        "carbon_cost": carbon_cost,
        "recovered_value_credit": recovered_value,
        "total_emissions_kg": total_emissions,
        "fixed_emissions_kg": fixed_emissions,
        "transport_emissions_kg": transport_emissions,
        "handling_emissions_kg": handling_emissions,
        "testing_emissions_kg": testing_emissions,
        "processing_emissions_kg": processing_emissions,
        "open_collection_hubs": sorted(open_hubs),
        "open_testing_centers": sorted(open_tests),
        "chemistry_summary": {
            chemistry: {
                "total": total_by_chem[chemistry],
                "high_value": high_value_by_chem[chemistry],
                "second_life": second_life_by_chem[chemistry],
                "recycling": recycle_by_chem[chemistry],
                "hydromet": hydromet_by_chem[chemistry],
                "pyromet": pyromet_by_chem[chemistry],
                "disposal": disposal_by_chem[chemistry],
            }
            for chemistry in CHEMISTRIES
        },
    }
    return diagnostics, errors


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    open_hubs, open_tests, flows, errors = parse_solution(solution_path, data)
    diagnostics, check_errors = compute_costs_and_checks(data, open_hubs, open_tests, flows)
    errors.extend(check_errors)
    feasible = not errors
    result: dict[str, Any] = {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective_sense": "minimize",
    }
    if feasible:
        result.update({
            "objective": diagnostics["total_cost"],
            "total_cost": diagnostics["total_cost"],
            "total_emissions_kg": diagnostics["total_emissions_kg"],
            "open_collection_hubs": diagnostics["open_collection_hubs"],
            "open_testing_centers": diagnostics["open_testing_centers"],
            "chemistry_summary": diagnostics["chemistry_summary"],
        })
    else:
        result.update({
            "objective": None,
            "total_cost": None,
            "total_emissions_kg": diagnostics.get("total_emissions_kg"),
        })
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate EV battery recycling network solution.")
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

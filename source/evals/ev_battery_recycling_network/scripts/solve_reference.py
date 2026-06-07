#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_solution import (  # noqa: E402
    CHEMISTRIES,
    DEFAULT_ENV_DIR,
    HIGH_VALUE_OUTLETS,
    RECYCLING_OUTLETS,
    b,
    demand,
    evaluate,
    f,
    load_data,
)


def lane_allowed(data: dict, stage: str, origin: str, destination: str, chemistry: str) -> bool:
    lane = data["lane_by_tuple"].get((stage, origin, destination))
    return lane is not None and b(lane, f"{chemistry}_allowed")


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    config = data["config"]
    markets = data["markets"]
    hubs = data["hubs"]
    tests = data["tests"]
    outlets = data["outlets"]
    policies = data["policies"]
    carbon_price = float(config["carbon_price_per_kg"])

    model = Model("ev_battery_recycling_network")

    open_hub = {h: model.addVar(vtype="B", name=f"open_hub[{h}]") for h in hubs}
    open_test = {t: model.addVar(vtype="B", name=f"open_test[{t}]") for t in tests}

    x1 = {}
    for market in markets:
        for hub, hub_row in hubs.items():
            for chemistry in CHEMISTRIES:
                if chemistry == "nmc" and not b(hub_row, "nmc_certified"):
                    continue
                if lane_allowed(data, "market_to_hub", market, hub, chemistry):
                    x1[market, hub, chemistry] = model.addVar(lb=0.0, vtype="C", name=f"x1[{market},{hub},{chemistry}]")

    x2 = {}
    for market in markets:
        for hub in hubs:
            for test in tests:
                for chemistry in CHEMISTRIES:
                    if lane_allowed(data, "hub_to_test", hub, test, chemistry):
                        x2[market, hub, test, chemistry] = model.addVar(lb=0.0, vtype="C", name=f"x2[{market},{hub},{test},{chemistry}]")

    x3 = {}
    for market, market_row in markets.items():
        low_trace = f(market_row, "traceability_score") < 0.74
        for test, test_row in tests.items():
            for outlet, outlet_row in outlets.items():
                for chemistry in CHEMISTRIES:
                    if not b(outlet_row, f"{chemistry}_allowed"):
                        continue
                    if not lane_allowed(data, "test_to_outlet", test, outlet, chemistry):
                        continue
                    if outlet_row["outlet_type"] == "remanufacturing":
                        if not b(test_row, "reman_certified"):
                            continue
                        if low_trace and not b(test_row, "audit_upgrade"):
                            continue
                    x3[market, test, outlet, chemistry] = model.addVar(lb=0.0, vtype="C", name=f"x3[{market},{test},{outlet},{chemistry}]")

    for market in markets:
        for chemistry in CHEMISTRIES:
            model.addCons(
                quicksum(x1[key] for key in x1 if key[0] == market and key[2] == chemistry) == demand(markets, market, chemistry),
                name=f"demand[{market},{chemistry}]",
            )

    for market in markets:
        for hub in hubs:
            for chemistry in CHEMISTRIES:
                inbound = quicksum(x1[key] for key in x1 if key == (market, hub, chemistry))
                outbound = quicksum(x2[key] for key in x2 if key[0] == market and key[1] == hub and key[3] == chemistry)
                model.addCons(inbound == outbound, name=f"hub_balance[{market},{hub},{chemistry}]")

    for market in markets:
        for test in tests:
            for chemistry in CHEMISTRIES:
                inbound = quicksum(x2[key] for key in x2 if key[0] == market and key[2] == test and key[3] == chemistry)
                outbound = quicksum(x3[key] for key in x3 if key[0] == market and key[1] == test and key[3] == chemistry)
                model.addCons(inbound == outbound, name=f"test_balance[{market},{test},{chemistry}]")

    for hub, row in hubs.items():
        throughput = quicksum(x1[key] for key in x1 if key[1] == hub)
        model.addCons(throughput <= f(row, "capacity_packs") * open_hub[hub], name=f"hub_capacity[{hub}]")
        model.addCons(throughput >= f(row, "min_throughput_if_open") * open_hub[hub], name=f"hub_min[{hub}]")

    for test, row in tests.items():
        throughput = quicksum(x2[key] for key in x2 if key[2] == test)
        model.addCons(throughput <= f(row, "capacity_packs") * open_test[test], name=f"test_capacity[{test}]")
        model.addCons(throughput >= f(row, "min_throughput_if_open") * open_test[test], name=f"test_min[{test}]")

    for outlet, row in outlets.items():
        model.addCons(
            quicksum(x3[key] for key in x3 if key[2] == outlet) <= f(row, "capacity_packs"),
            name=f"outlet_capacity[{outlet}]",
        )

    for lane_id, lane in data["lanes"].items():
        stage = lane["stage"]
        origin = lane["from_id"]
        destination = lane["to_id"]
        if stage == "market_to_hub":
            used = quicksum(x1[key] for key in x1 if key[0] == origin and key[1] == destination)
        elif stage == "hub_to_test":
            used = quicksum(x2[key] for key in x2 if key[1] == origin and key[2] == destination)
        else:
            used = quicksum(x3[key] for key in x3 if key[1] == origin and key[2] == destination)
        model.addCons(used <= f(lane, "capacity_packs"), name=f"lane_capacity[{lane_id}]")

    for market, row in markets.items():
        market_total = sum(demand(markets, market, chemistry) for chemistry in CHEMISTRIES)
        audited_flow = quicksum(x2[key] for key in x2 if key[0] == market and b(tests[key[2]], "audit_upgrade"))
        model.addCons(audited_flow >= f(row, "min_audited_test_share") * market_total, name=f"audited_share[{market}]")
        for chemistry in CHEMISTRIES:
            high_value = quicksum(
                x3[key]
                for key in x3
                if key[0] == market and key[3] == chemistry and outlets[key[2]]["outlet_type"] in HIGH_VALUE_OUTLETS
            )
            model.addCons(
                high_value <= (1.0 - f(row, f"damaged_{chemistry}_share")) * demand(markets, market, chemistry),
                name=f"damage_high_value[{market},{chemistry}]",
            )

    for chemistry in CHEMISTRIES:
        total = sum(demand(markets, market, chemistry) for market in markets)
        policy = policies[chemistry]
        high_value = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["outlet_type"] in HIGH_VALUE_OUTLETS)
        second_life = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["outlet_type"] == "second_life")
        recycling = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["outlet_type"] in RECYCLING_OUTLETS)
        disposal = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["outlet_type"] == "disposal")
        hydromet = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["technology"] == "hydromet")
        pyromet = quicksum(x3[key] for key in x3 if key[3] == chemistry and outlets[key[2]]["technology"] == "pyromet")
        model.addCons(high_value >= f(policy, "min_high_value_share") * total, name=f"high_value_floor[{chemistry}]")
        model.addCons(second_life >= f(policy, "min_second_life_share") * total, name=f"second_life_floor[{chemistry}]")
        model.addCons(recycling >= f(policy, "min_recycle_share") * total, name=f"recycling_floor[{chemistry}]")
        model.addCons(disposal <= f(policy, "max_disposal_share") * total, name=f"disposal_cap[{chemistry}]")
        model.addCons(hydromet >= f(policy, "min_hydromet_share_of_recycling") * recycling, name=f"hydromet_share[{chemistry}]")
        model.addCons(pyromet <= f(policy, "max_pyromet_share_of_recycling") * recycling, name=f"pyromet_share[{chemistry}]")

    fixed_cost = quicksum((f(hubs[h], "fixed_cost") + carbon_price * f(hubs[h], "fixed_emission_kg")) * open_hub[h] for h in hubs)
    fixed_cost += quicksum((f(tests[t], "fixed_cost") + carbon_price * f(tests[t], "fixed_emission_kg")) * open_test[t] for t in tests)

    variable_cost = []
    carbon_terms = []
    for (market, hub, chemistry), var in x1.items():
        lane = data["lane_by_tuple"]["market_to_hub", market, hub]
        variable_cost.append(var * (f(lane, "distance_km") * f(lane, "cost_per_pack_km") + f(hubs[hub], "handling_cost_per_pack")))
        carbon_terms.append(var * (f(lane, "distance_km") * f(lane, "emission_kg_per_pack_km") + f(hubs[hub], "handling_emission_kg_per_pack")))
    for (market, hub, test, chemistry), var in x2.items():
        lane = data["lane_by_tuple"]["hub_to_test", hub, test]
        variable_cost.append(var * (f(lane, "distance_km") * f(lane, "cost_per_pack_km") + f(tests[test], "test_cost_per_pack")))
        carbon_terms.append(var * (f(lane, "distance_km") * f(lane, "emission_kg_per_pack_km") + f(tests[test], "test_emission_kg_per_pack")))
    for (market, test, outlet, chemistry), var in x3.items():
        lane = data["lane_by_tuple"]["test_to_outlet", test, outlet]
        outlet_row = outlets[outlet]
        variable_cost.append(
            var
            * (
                f(lane, "distance_km") * f(lane, "cost_per_pack_km")
                + f(outlet_row, f"processing_cost_{chemistry}")
                - f(outlet_row, f"recovered_value_{chemistry}")
            )
        )
        carbon_terms.append(var * (f(lane, "distance_km") * f(lane, "emission_kg_per_pack_km") + f(outlet_row, f"processing_emission_{chemistry}")))

    fixed_emissions = quicksum(f(hubs[h], "fixed_emission_kg") * open_hub[h] for h in hubs)
    fixed_emissions += quicksum(f(tests[t], "fixed_emission_kg") * open_test[t] for t in tests)
    total_carbon = fixed_emissions + quicksum(carbon_terms)
    model.addCons(total_carbon <= float(config["carbon_cap_kg"]), name="carbon_cap")
    model.setObjective(fixed_cost + quicksum(variable_cost) + carbon_price * quicksum(carbon_terms), "minimize")
    return model, data, {"open_hub": open_hub, "open_test": open_test, "x1": x1, "x2": x2, "x3": x3}


def write_solution(path: Path, model: Model, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["record_type", "stage", "origin_id", "destination_id", "market_id", "chemistry", "quantity"],
        )
        writer.writeheader()
        for hub, var in sorted(variables["open_hub"].items()):
            if model.getVal(var) > 0.5:
                writer.writerow({
                    "record_type": "open",
                    "stage": "collection_hub",
                    "origin_id": hub,
                    "destination_id": "",
                    "market_id": "",
                    "chemistry": "",
                    "quantity": "1",
                })
        for test, var in sorted(variables["open_test"].items()):
            if model.getVal(var) > 0.5:
                writer.writerow({
                    "record_type": "open",
                    "stage": "testing_center",
                    "origin_id": test,
                    "destination_id": "",
                    "market_id": "",
                    "chemistry": "",
                    "quantity": "1",
                })
        for (market, hub, chemistry), var in sorted(variables["x1"].items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({
                    "record_type": "flow",
                    "stage": "market_to_hub",
                    "origin_id": market,
                    "destination_id": hub,
                    "market_id": market,
                    "chemistry": chemistry,
                    "quantity": f"{value:.8f}",
                })
        for (market, hub, test, chemistry), var in sorted(variables["x2"].items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({
                    "record_type": "flow",
                    "stage": "hub_to_test",
                    "origin_id": hub,
                    "destination_id": test,
                    "market_id": market,
                    "chemistry": chemistry,
                    "quantity": f"{value:.8f}",
                })
        for (market, test, outlet, chemistry), var in sorted(variables["x3"].items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({
                    "record_type": "flow",
                    "stage": "test_to_outlet",
                    "origin_id": test,
                    "destination_id": outlet,
                    "market_id": market,
                    "chemistry": chemistry,
                    "quantity": f"{value:.8f}",
                })


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    model, data, variables = build_model(env_dir)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    if quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")
    if model.getNSols() == 0:
        raise RuntimeError(f"reference solve found no incumbent; status {status}")
    write_solution(output, model, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {json.dumps(evaluation, indent=2)}")
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    return {
        "status": status,
        "objective": float(evaluation["objective"]),
        "total_cost": float(evaluation["total_cost"]),
        "total_emissions_kg": float(evaluation["total_emissions_kg"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve EV battery recycling network reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/ev_battery_recycling_network_reference_solution.csv"))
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

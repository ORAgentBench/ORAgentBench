#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "synchromodal_freight_recovery"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fobj:
        return list(csv.DictReader(fobj))


def to_float(row: dict[str, Any], key: str) -> float:
    return float(row[key])


def to_int(row: dict[str, Any], key: str) -> int:
    return int(float(row[key]))


def flag(row: dict[str, Any], key: str) -> bool:
    return str(row[key]).strip().lower() in {"1", "true", "yes", "y"}


def day_index(minute: float) -> int:
    return int(minute // 1440) + 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    orders = {row["order_id"]: row for row in read_csv(data_dir / "orders.csv")}
    terminals = {row["terminal_id"]: row for row in read_csv(data_dir / "terminals.csv")}
    lanes = {row["lane_id"]: row for row in read_csv(data_dir / "lanes.csv")}
    operator_contracts = {
        (row["operator"], to_int(row, "day")): row
        for row in read_csv(data_dir / "operator_contracts.csv")
    }
    service_requirements = {
        row["priority"]: to_float(row, "min_accept_teu")
        for row in read_csv(data_dir / "service_requirements.csv")
    }
    transfer_rules = {row["terminal_id"]: row for row in read_csv(data_dir / "transfer_rules.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    lane_adjustments = {
        (row["scenario_id"], row["lane_id"]): row
        for row in read_csv(data_dir / "scenario_lane_adjustments.csv")
    }
    terminal_limits = {
        (row["scenario_id"], row["terminal_id"], to_int(row, "day")): to_float(row, "throughput_teu")
        for row in read_csv(data_dir / "scenario_terminal_limits.csv")
    }
    terminal_resource_limits = {
        (row["scenario_id"], row["terminal_id"], to_int(row, "day"), row["resource_type"]): row
        for row in read_csv(data_dir / "terminal_resource_limits.csv")
    }
    return {
        "config": config,
        "orders": orders,
        "terminals": terminals,
        "lanes": lanes,
        "operator_contracts": operator_contracts,
        "service_requirements": service_requirements,
        "transfer_rules": transfer_rules,
        "scenarios": scenarios,
        "lane_adjustments": lane_adjustments,
        "terminal_limits": terminal_limits,
        "terminal_resource_limits": terminal_resource_limits,
    }


def scenario_adjustment(data: dict[str, Any], scenario_id: str, lane_id: str) -> dict[str, Any]:
    lane = data["lanes"][lane_id]
    row = data["lane_adjustments"].get((scenario_id, lane_id))
    if row is None:
        return {
            "capacity_teu": to_float(lane, "scenario_capacity_teu"),
            "departure_delay_minutes": 0.0,
            "arrival_delay_minutes": 0.0,
            "spot_surcharge_per_teu": 0.0,
            "cancelled": "0",
        }
    return row


def adjusted_capacity(data: dict[str, Any], scenario_id: str, lane_id: str) -> float:
    adj = scenario_adjustment(data, scenario_id, lane_id)
    if flag(adj, "cancelled"):
        return 0.0
    return to_float(adj, "capacity_teu")


def actual_departure(data: dict[str, Any], scenario_id: str | None, lane_id: str) -> float:
    lane = data["lanes"][lane_id]
    if scenario_id is None:
        return to_float(lane, "depart_minute")
    return to_float(lane, "depart_minute") + to_float(
        scenario_adjustment(data, scenario_id, lane_id),
        "departure_delay_minutes",
    )


def actual_arrival(data: dict[str, Any], scenario_id: str | None, lane_id: str) -> float:
    lane = data["lanes"][lane_id]
    if scenario_id is None:
        return to_float(lane, "arrive_minute")
    return to_float(lane, "arrive_minute") + to_float(
        scenario_adjustment(data, scenario_id, lane_id),
        "arrival_delay_minutes",
    )


def transfer_minutes(data: dict[str, Any], order: dict[str, str], terminal_id: str) -> float:
    rule = data["transfer_rules"][terminal_id]
    minutes = to_float(rule, "base_transfer_minutes")
    if flag(order, "reefer"):
        minutes += to_float(rule, "reefer_extra_minutes")
    if flag(order, "hazmat"):
        minutes += to_float(rule, "hazmat_extra_minutes")
    return minutes


def terminal_compatible(data: dict[str, Any], order: dict[str, str], terminal_id: str) -> bool:
    terminal = data["terminals"][terminal_id]
    if flag(order, "reefer") and not flag(terminal, "reefer_supported"):
        return False
    if flag(order, "hazmat") and not flag(terminal, "hazmat_allowed"):
        return False
    return True


def lane_compatible(order: dict[str, str], lane: dict[str, str]) -> bool:
    if flag(order, "reefer") and not flag(lane, "reefer_allowed"):
        return False
    if flag(order, "hazmat") and not flag(lane, "hazmat_allowed"):
        return False
    return True


def path_metrics(
    data: dict[str, Any],
    order: dict[str, str],
    path: list[str],
    scenario_id: str | None,
) -> tuple[dict[str, Any] | None, list[str]]:
    errors: list[str] = []
    config = data["config"]
    if not path:
        return None, ["Path is empty"]
    if len(path) > int(config["max_path_legs"]):
        errors.append(f"Path has {len(path)} legs, above max_path_legs")
    if len(path) - 1 > to_int(order, "max_transfers"):
        errors.append(f"Path has too many transfers for order {order['order_id']}")

    current_terminal = order["origin"]
    previous_arrival: float | None = None
    booking_cost = 0.0
    move_cost = 0.0
    transfer_cost = 0.0
    emissions = 0.0
    nonroad_teu = 0.0
    total_lane_teu = 0.0
    terminal_events: list[tuple[str, int, float]] = []
    resource_events: list[tuple[str, int, str, float]] = []
    teu = to_float(order, "teu")
    final_arrival = None

    for idx, lane_id in enumerate(path):
        lane = data["lanes"].get(lane_id)
        if lane is None:
            errors.append(f"Unknown lane_id {lane_id}")
            continue
        if lane["origin"] != current_terminal:
            errors.append(f"Lane {lane_id} starts at {lane['origin']} but expected {current_terminal}")
        if not lane_compatible(order, lane):
            errors.append(f"Lane {lane_id} is not compatible with order {order['order_id']}")
        for terminal_id in (lane["origin"], lane["destination"]):
            if not terminal_compatible(data, order, terminal_id):
                errors.append(f"Terminal {terminal_id} is not compatible with order {order['order_id']}")
        if scenario_id is not None and adjusted_capacity(data, scenario_id, lane_id) <= EPS:
            errors.append(f"Lane {lane_id} has no usable capacity in scenario {scenario_id}")

        depart = actual_departure(data, scenario_id, lane_id)
        arrive = actual_arrival(data, scenario_id, lane_id)
        if arrive + EPS < depart:
            errors.append(f"Lane {lane_id} arrives before it departs")
        if idx == 0:
            if depart + EPS < to_float(order, "ready_minute"):
                errors.append(f"Order {order['order_id']} departs before ready_minute")
            terminal_events.append((lane["origin"], day_index(depart), teu))
            if flag(order, "reefer"):
                resource_events.append((lane["origin"], day_index(depart), "reefer_plug", teu))
            if flag(order, "hazmat"):
                resource_events.append((lane["origin"], day_index(depart), "hazmat_inspection", teu))
        else:
            assert previous_arrival is not None
            required = transfer_minutes(data, order, lane["origin"])
            if depart + EPS < previous_arrival + required:
                errors.append(f"Transfer at {lane['origin']} before required handling time")
            terminal_events.append((lane["origin"], day_index(depart), teu))
            if flag(order, "reefer"):
                resource_events.append((lane["origin"], day_index(depart), "reefer_plug", teu))
            if flag(order, "hazmat"):
                resource_events.append((lane["origin"], day_index(depart), "hazmat_inspection", teu))
            transfer_cost += to_float(data["transfer_rules"][lane["origin"]], "transfer_cost_per_teu") * teu
        booking_cost += to_float(lane, "booking_cost_per_teu") * teu
        move_cost += to_float(lane, "move_cost_per_teu") * teu
        emissions += to_float(lane, "emissions_kg_per_teu") * teu
        if lane["mode"] != "truck":
            nonroad_teu += teu
        total_lane_teu += teu
        current_terminal = lane["destination"]
        previous_arrival = arrive
        final_arrival = arrive

    if current_terminal != order["destination"]:
        errors.append(f"Path ends at {current_terminal}, expected {order['destination']}")
    if final_arrival is None:
        errors.append("Path has no arrival")
        final_arrival = float("inf")
    max_arrival = to_float(order, "due_minute") + float(config["max_lateness_minutes"])
    if final_arrival > max_arrival + EPS:
        errors.append(f"Order {order['order_id']} arrives after maximum lateness tolerance")
    late_minutes = max(0.0, final_arrival - to_float(order, "due_minute"))
    late_cost = (late_minutes / 60.0) * to_float(order, "late_cost_per_teu_hour") * teu
    metrics = {
        "booking_cost": booking_cost,
        "move_cost": move_cost,
        "transfer_cost": transfer_cost,
        "late_cost": late_cost,
        "emissions": emissions,
        "nonroad_teu": nonroad_teu,
        "total_lane_teu": total_lane_teu,
        "arrival": final_arrival,
        "terminal_events": terminal_events,
        "resource_events": resource_events,
    }
    return metrics, errors


def cvar_value(costs: dict[str, float], probabilities: dict[str, float], alpha: float) -> float:
    if not costs:
        return 0.0
    candidates = sorted(set(costs.values()))
    best = float("inf")
    for eta in candidates:
        value = eta + sum(probabilities[sid] * max(0.0, cost - eta) for sid, cost in costs.items()) / (1.0 - alpha)
        best = min(best, value)
    return best


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    try:
        payload = json.loads(solution_path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {}, [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict) or not isinstance(payload.get("orders"), list):
        return {}, ["Solution JSON must contain an 'orders' list"]
    parsed: dict[str, Any] = {}
    for idx, item in enumerate(payload["orders"]):
        if not isinstance(item, dict):
            errors.append(f"orders[{idx}] must be an object")
            continue
        order_id = str(item.get("order_id", "")).strip()
        if order_id not in data["orders"]:
            errors.append(f"orders[{idx}] has unknown order_id {order_id}")
            continue
        if order_id in parsed:
            errors.append(f"Order {order_id} appears more than once")
            continue
        accept = item.get("accept")
        if not isinstance(accept, bool):
            errors.append(f"Order {order_id}: accept must be boolean")
            continue
        reserved_path = item.get("reserved_path")
        scenario_plans = item.get("scenario_plans")
        if not isinstance(reserved_path, list) or not all(isinstance(x, str) for x in reserved_path):
            errors.append(f"Order {order_id}: reserved_path must be a list of lane ids")
            reserved_path = []
        if not isinstance(scenario_plans, list):
            errors.append(f"Order {order_id}: scenario_plans must be a list")
            scenario_plans = []
        parsed_plans: dict[str, list[str]] = {}
        for plan_idx, plan in enumerate(scenario_plans):
            if not isinstance(plan, dict):
                errors.append(f"Order {order_id}: scenario_plans[{plan_idx}] must be an object")
                continue
            scenario_id = str(plan.get("scenario_id", "")).strip()
            if scenario_id not in data["scenarios"]:
                errors.append(f"Order {order_id}: unknown scenario_id {scenario_id}")
                continue
            if scenario_id in parsed_plans:
                errors.append(f"Order {order_id}: duplicate scenario plan {scenario_id}")
                continue
            path = plan.get("path")
            if not isinstance(path, list) or not all(isinstance(x, str) for x in path):
                errors.append(f"Order {order_id}: path for {scenario_id} must be a list of lane ids")
                continue
            parsed_plans[scenario_id] = path
        parsed[order_id] = {
            "accept": accept,
            "reserved_path": reserved_path,
            "scenario_plans": parsed_plans,
        }
    missing = sorted(set(data["orders"]) - set(parsed))
    if missing:
        errors.append(f"Missing order plans for: {', '.join(missing)}")
    return parsed, errors


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    plans, errors = parse_solution(solution_path, data)
    first_stage_cost = 0.0
    scenario_costs = {sid: 0.0 for sid in data["scenarios"]}
    scenario_emissions = {sid: 0.0 for sid in data["scenarios"]}
    booking_use: dict[str, float] = defaultdict(float)
    lane_use: dict[tuple[str, str], float] = defaultdict(float)
    terminal_use: dict[tuple[str, str, int], float] = defaultdict(float)
    terminal_resource_use: dict[tuple[str, str, int, str], float] = defaultdict(float)
    operator_booking_use: dict[tuple[str, int], float] = defaultdict(float)
    accepted_teu_by_priority: dict[str, float] = defaultdict(float)
    base_nonroad_teu = 0.0
    base_total_lane_teu = 0.0
    scenario_nonroad_teu = {sid: 0.0 for sid in data["scenarios"]}
    scenario_total_lane_teu = {sid: 0.0 for sid in data["scenarios"]}

    for order_id, order in data["orders"].items():
        if order_id not in plans:
            continue
        plan = plans[order_id]
        teu = to_float(order, "teu")
        if not plan["accept"]:
            if plan["reserved_path"] or plan["scenario_plans"]:
                errors.append(f"Rejected order {order_id} must not include paths")
            first_stage_cost += to_float(order, "reject_penalty")
            continue
        accepted_teu_by_priority[order["priority"]] += teu
        if not plan["reserved_path"]:
            errors.append(f"Accepted order {order_id} must include a reserved path")
            continue
        missing_scenarios = sorted(set(data["scenarios"]) - set(plan["scenario_plans"]))
        extra_scenarios = sorted(set(plan["scenario_plans"]) - set(data["scenarios"]))
        if missing_scenarios:
            errors.append(f"Order {order_id} missing scenario plans: {', '.join(missing_scenarios)}")
        if extra_scenarios:
            errors.append(f"Order {order_id} has extra scenario plans: {', '.join(extra_scenarios)}")

        base_metrics, base_errors = path_metrics(data, order, plan["reserved_path"], None)
        errors.extend(f"Order {order_id} reserved path: {msg}" for msg in base_errors)
        if base_metrics is not None:
            first_stage_cost += base_metrics["booking_cost"]
            base_nonroad_teu += base_metrics["nonroad_teu"]
            base_total_lane_teu += base_metrics["total_lane_teu"]
            for lane_id in plan["reserved_path"]:
                booking_use[lane_id] += teu
                lane = data["lanes"].get(lane_id)
                if lane is not None:
                    operator_booking_use[lane["operator"], day_index(to_float(lane, "depart_minute"))] += teu

        reserved_set = set(plan["reserved_path"])
        for scenario_id, scenario_path in plan["scenario_plans"].items():
            metrics, path_errors = path_metrics(data, order, scenario_path, scenario_id)
            errors.extend(f"Order {order_id} scenario {scenario_id}: {msg}" for msg in path_errors)
            if metrics is None:
                continue
            spot_extra = 0.0
            for lane_id in scenario_path:
                lane_use[scenario_id, lane_id] += teu
                if lane_id not in reserved_set:
                    spot_extra += (
                        float(config["spot_surcharge_per_teu"])
                        + float(config["unreserved_lane_penalty_per_teu"])
                        + to_float(scenario_adjustment(data, scenario_id, lane_id), "spot_surcharge_per_teu")
                    ) * teu
            for terminal_id, day, used_teu in metrics["terminal_events"]:
                terminal_use[scenario_id, terminal_id, day] += used_teu
            for terminal_id, day, resource_type, used_teu in metrics["resource_events"]:
                terminal_resource_use[scenario_id, terminal_id, day, resource_type] += used_teu
            scenario_costs[scenario_id] += metrics["move_cost"] + metrics["transfer_cost"] + metrics["late_cost"] + spot_extra
            scenario_emissions[scenario_id] += metrics["emissions"]
            scenario_nonroad_teu[scenario_id] += metrics["nonroad_teu"]
            scenario_total_lane_teu[scenario_id] += metrics["total_lane_teu"]

    for lane_id, used in sorted(booking_use.items()):
        capacity = to_float(data["lanes"][lane_id], "booking_capacity_teu")
        if used > capacity + EPS:
            errors.append(f"Booking capacity exceeded on {lane_id}: {used:.3f} > {capacity:.3f}")
    for priority, minimum in sorted(data["service_requirements"].items()):
        accepted = accepted_teu_by_priority.get(priority, 0.0)
        if accepted + EPS < minimum:
            errors.append(f"Accepted TEU for priority {priority} is below service floor: {accepted:.3f} < {minimum:.3f}")
    for (operator, day), used in sorted(operator_booking_use.items()):
        contract = data["operator_contracts"].get((operator, day))
        if contract is None:
            continue
        maximum = to_float(contract, "max_booking_teu")
        if used > maximum + EPS:
            errors.append(f"Operator contract cap exceeded on {operator}/day {day}: {used:.3f} > {maximum:.3f}")
        first_stage_cost += to_float(contract, "activation_cost")
        shortfall = max(0.0, to_float(contract, "min_booking_teu") - used)
        first_stage_cost += shortfall * to_float(contract, "shortfall_cost_per_teu")
    for (scenario_id, lane_id), used in sorted(lane_use.items()):
        capacity = adjusted_capacity(data, scenario_id, lane_id)
        if used > capacity + EPS:
            errors.append(f"Scenario capacity exceeded on {scenario_id}/{lane_id}: {used:.3f} > {capacity:.3f}")
    for (scenario_id, terminal_id, day), used in sorted(terminal_use.items()):
        capacity = data["terminal_limits"].get((scenario_id, terminal_id, day))
        if capacity is None:
            errors.append(f"No terminal throughput limit for {scenario_id}/{terminal_id}/day {day}")
        elif used > capacity + EPS:
            errors.append(f"Terminal throughput exceeded on {scenario_id}/{terminal_id}/day {day}: {used:.3f} > {capacity:.3f}")
    for (scenario_id, terminal_id, day, resource_type), used in sorted(terminal_resource_use.items()):
        row = data["terminal_resource_limits"].get((scenario_id, terminal_id, day, resource_type))
        if row is not None:
            overflow = max(0.0, used - to_float(row, "capacity_teu"))
            scenario_costs[scenario_id] += overflow * to_float(row, "overflow_cost_per_teu")

    min_share = float(config["min_nonroad_teu_share"])
    if base_total_lane_teu > EPS and base_nonroad_teu + EPS < min_share * base_total_lane_teu:
        errors.append("Reserved plan misses the minimum rail/waterway TEU-share commitment")
    for scenario_id in data["scenarios"]:
        total = scenario_total_lane_teu[scenario_id]
        if total > EPS and scenario_nonroad_teu[scenario_id] + EPS < min_share * total:
            errors.append(f"Scenario {scenario_id} misses the minimum rail/waterway TEU-share commitment")

    for scenario_id, emissions in scenario_emissions.items():
        excess = max(0.0, emissions - float(config["emission_cap_kg_per_scenario"]))
        scenario_costs[scenario_id] += excess * float(config["emission_penalty_per_kg"])

    probabilities = {sid: to_float(row, "probability") for sid, row in data["scenarios"].items()}
    probability_sum = sum(probabilities.values())
    if abs(probability_sum - 1.0) > 1e-6:
        errors.append(f"Scenario probabilities sum to {probability_sum:.6f}, expected 1.0")
    expected_cost = sum(probabilities[sid] * scenario_costs[sid] for sid in data["scenarios"])
    tail_cost = cvar_value(scenario_costs, probabilities, float(config["tail_risk_alpha"]))
    objective = first_stage_cost + expected_cost + float(config["tail_risk_weight"]) * tail_cost

    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": objective if feasible else None,
        "first_stage_cost": first_stage_cost,
        "expected_scenario_cost": expected_cost,
        "cvar_cost": tail_cost,
        "scenario_costs": scenario_costs,
        "scenario_emissions": scenario_emissions,
        "accepted_orders": sum(1 for plan in plans.values() if plan.get("accept")),
        "rejected_orders": sum(1 for plan in plans.values() if not plan.get("accept")),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True)
    parser.add_argument("--env-dir", default=str(DEFAULT_ENV_DIR))
    args = parser.parse_args()
    result = validate_and_score(Path(args.solution), Path(args.env_dir))
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    base_zone_allowed,
    corridor_extra_minutes,
    corridor_rule,
    distance_km,
    f,
    flag,
    load_data,
    point_response_minutes,
    service_hours,
    validate_and_score,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    data = load_data(env_dir)
    config = data["config"]
    model = Model("naloxone_drone_response_network_design")
    model.hideOutput()

    bases = list(sorted(data["bases"]))
    zones = list(sorted(data["zones"]))
    scenarios = list(sorted(data["scenarios"]))
    open_var = {bid: model.addVar(vtype="B", name=f"open[{bid}]") for bid in bases}
    drones = {
        bid: model.addVar(vtype="I", lb=0, ub=int(float(data["bases"][bid]["max_drones"])), name=f"drones[{bid}]")
        for bid in bases
    }
    kits = {
        bid: model.addVar(vtype="I", lb=0, ub=int(float(data["bases"][bid]["kit_capacity"])), name=f"kits[{bid}]")
        for bid in bases
    }
    ground = {(sid, zid): model.addVar(vtype="B", name=f"ground[{sid},{zid}]") for sid in scenarios for zid in zones}
    fly: dict[tuple[str, str, str], Any] = {}
    for sid in scenarios:
        for zid in zones:
            for bid in bases:
                allowed, _reason = base_zone_allowed(data, sid, bid, zid)
                if allowed and corridor_operational(data, sid, bid, zid):
                    fly[(sid, zid, bid)] = model.addVar(vtype="B", name=f"fly[{sid},{zid},{bid}]")

    model.addCons(
        quicksum(open_var[bid] for bid in bases) >= int(config["min_open_bases"]),
        name="min_open_bases",
    )
    model.addCons(
        quicksum(open_var[bid] for bid in bases) <= int(config["max_open_bases"]),
        name="max_open_bases",
    )
    model.addCons(quicksum(drones[bid] for bid in bases) <= int(config["total_drones_available"]), name="fleet_limit")
    total_cost = quicksum(
        f(data["bases"][bid], "fixed_cost") * open_var[bid]
        + float(config["drone_weekly_cost"]) * drones[bid]
        + float(config["kit_unit_cost"]) * kits[bid]
        for bid in bases
    )
    model.addCons(total_cost <= float(config["weekly_budget"]), name="weekly_budget")

    for bid in bases:
        base = data["bases"][bid]
        model.addCons(drones[bid] <= int(float(base["max_drones"])) * open_var[bid], name=f"base_drone_cap[{bid}]")
        model.addCons(kits[bid] <= int(float(base["kit_capacity"])) * open_var[bid], name=f"base_kit_cap[{bid}]")
        model.addCons(drones[bid] >= open_var[bid], name=f"open_base_has_drone[{bid}]")
        model.addCons(kits[bid] >= open_var[bid], name=f"open_base_has_kit[{bid}]")

    for region, row in data["region_staffing"].items():
        region_bases = [bid for bid in bases if data["bases"][bid]["region"] == region]
        model.addCons(
            quicksum(open_var[bid] for bid in region_bases) <= int(float(row["max_open_bases"])),
            name=f"region_open_cap[{region}]",
        )
        model.addCons(
            quicksum(drones[bid] for bid in region_bases) <= int(float(row["max_drones"])),
            name=f"region_drone_cap[{region}]",
        )

    for sid in scenarios:
        for zid in zones:
            model.addCons(
                ground[(sid, zid)] + quicksum(fly[(sid, zid, bid)] for bid in bases if (sid, zid, bid) in fly) == 1.0,
                name=f"cover[{sid},{zid}]",
            )
            for bid in bases:
                if (sid, zid, bid) not in fly:
                    continue
                model.addCons(fly[(sid, zid, bid)] <= open_var[bid], name=f"fly_requires_open[{sid},{zid},{bid}]")
                zone = data["zones"][zid]
                if flag(zone, "priority_zone") and not flag(data["scenarios"][sid], "no_fly"):
                    target = f(data["equity"][zone["equity_group"]], "response_target_min")
                    backup_options = [
                        other
                        for other in bases
                        if other != bid
                        and (sid, zid, other) in fly
                        and point_response_minutes(data, sid, other, zid, 0.0)
                        <= target + float(config["high_priority_backup_extra_minutes"])
                    ]
                    model.addCons(
                        quicksum(open_var[other] for other in backup_options) >= fly[(sid, zid, bid)],
                        name=f"backup_open[{sid},{zid},{bid}]",
                    )

    for sid in scenarios:
        scenario = data["scenarios"][sid]
        total_calls = sum(scenario_calls(data, sid, zid) for zid in zones)
        if not flag(scenario, "no_fly"):
            model.addCons(
                quicksum(scenario_calls(data, sid, zid) * ground[(sid, zid)] for zid in zones)
                <= float(config["max_ground_share_flyable"]) * total_calls,
                name=f"flyable_ground_share[{sid}]",
            )
        for district in {data["zones"][zid]["district"] for zid in zones}:
            district_zones = [zid for zid in zones if data["zones"][zid]["district"] == district]
            cap = data["ground_capacity"].get((sid, district), 0.0)
            model.addCons(
                quicksum(scenario_calls(data, sid, zid) * ground[(sid, zid)] for zid in district_zones) <= cap,
                name=f"ground_cap[{sid},{district}]",
            )

    corridor_keys = set()
    for sid in scenarios:
        for bid in bases:
            for zid in zones:
                key = corridor_key(data, sid, bid, zid)
                if key is not None:
                    corridor_keys.add(key)
    for sid, origin_region, district in sorted(corridor_keys):
        terms = []
        cap = None
        for bid in bases:
            if data["bases"][bid]["region"] != origin_region:
                continue
            for zid in zones:
                if data["zones"][zid]["district"] != district or (sid, zid, bid) not in fly:
                    continue
                terms.append(scenario_calls(data, sid, zid) * fly[(sid, zid, bid)])
                cap = corridor_cap(data, sid, bid, zid)
        if terms and cap is not None:
            model.addCons(quicksum(terms) <= cap, name=f"corridor_cap[{sid},{origin_region},{district}]")

    for sid in scenarios:
        for bid in bases:
            assigned_call_terms = [
                scenario_calls(data, sid, zid) * fly[(sid, zid, bid)]
                for zid in zones
                if (sid, zid, bid) in fly
            ]
            if not assigned_call_terms:
                continue
            model.addCons(
                quicksum(
                    scenario_calls(data, sid, zid) * service_hours(data, sid, bid, zid) * fly[(sid, zid, bid)]
                    for zid in zones
                    if (sid, zid, bid) in fly
                )
                <= float(config["max_queue_utilization"]) * float(config["daily_service_hours"]) * drones[bid],
                name=f"queue_utilization[{sid},{bid}]",
            )
            model.addCons(
                quicksum(assigned_call_terms) * f(data["scenarios"][sid], "kit_reserve_factor") <= kits[bid],
                name=f"kit_reserve[{sid},{bid}]",
            )

    for sid in scenarios:
        scenario = data["scenarios"][sid]
        for group, req in data["equity"].items():
            group_zones = [zid for zid in zones if data["zones"][zid]["equity_group"] == group]
            total_group_calls = sum(scenario_calls(data, sid, zid) for zid in group_zones)
            required = f(req, "tail_min_fast_share") if f(scenario, "weather_severity") >= 1 else f(req, "min_fast_share")
            fast_terms = []
            for zid in group_zones:
                ground_fast = f(data["zones"][zid], "baseline_ems_min") * f(scenario, "ground_time_multiplier") <= f(req, "response_target_min") + 1e-7
                if ground_fast:
                    fast_terms.append(scenario_calls(data, sid, zid) * ground[(sid, zid)])
                for bid in bases:
                    if (sid, zid, bid) in fly and point_response_minutes(data, sid, bid, zid, 0.0) <= f(req, "response_target_min") + 1e-7:
                        fast_terms.append(scenario_calls(data, sid, zid) * fly[(sid, zid, bid)])
            model.addCons(quicksum(fast_terms) >= required * total_group_calls, name=f"equity_fast[{sid},{group}]")

    probabilities = {sid: f(row, "probability") for sid, row in data["scenarios"].items()}
    response_terms = []
    ground_terms = []
    for sid in scenarios:
        scenario = data["scenarios"][sid]
        for zid in zones:
            calls = scenario_calls(data, sid, zid)
            risk_calls = calls * f(data["zones"][zid], "risk_weight")
            response_terms.append(
                probabilities[sid]
                * risk_calls
                * f(data["zones"][zid], "baseline_ems_min")
                * f(scenario, "ground_time_multiplier")
                * ground[(sid, zid)]
            )
            ground_terms.append(probabilities[sid] * calls * ground[(sid, zid)])
            for bid in bases:
                if (sid, zid, bid) in fly:
                    response_terms.append(
                        probabilities[sid] * risk_calls * point_response_minutes(data, sid, bid, zid, 0.0) * fly[(sid, zid, bid)]
                    )
    weights = config["weights"]
    model.setObjective(
        float(weights["weekly_cost"]) * total_cost
        + float(weights["expected_response_minutes"]) * quicksum(response_terms)
        + float(weights["ground_fallback"]) * quicksum(ground_terms),
        "minimize",
    )
    return model


def model_guided_policy(data: dict[str, Any], env_dir: Path, time_limit: float) -> dict[str, Any] | None:
    model = build_model(env_dir)
    model.setParam("limits/time", min(max(time_limit * 0.25, 5.0), 45.0))
    model.setParam("limits/gap", 0.02)
    model.optimize()
    if model.getNSols() == 0:
        return None

    open_bases: set[str] = set()
    base_plan: dict[str, dict[str, Any]] = {}
    for base_id in data["bases"]:
        base_plan[base_id] = {"mode": "closed", "drones": 0, "kits": 0, "line_no": 0}
    dispatch: dict[tuple[str, str], dict[str, Any]] = {}
    chosen: dict[tuple[str, str], str] = {}
    ground_pairs: set[tuple[str, str]] = set()
    for var in model.getVars():
        value = model.getVal(var)
        name = var.name
        if name.startswith("open[") and value > 0.5:
            base_id = name[len("open[") : -1]
            open_bases.add(base_id)
        elif name.startswith("drones["):
            base_id = name[len("drones[") : -1]
            base_plan[base_id]["drones"] = int(round(value))
        elif name.startswith("kits["):
            base_id = name[len("kits[") : -1]
            base_plan[base_id]["kits"] = int(math.ceil(value - 1e-7))
        elif name.startswith("fly[") and value > 0.5:
            scenario_id, zone_id, base_id = name[len("fly[") : -1].split(",", 2)
            chosen[(scenario_id, zone_id)] = base_id
        elif name.startswith("ground[") and value > 0.5:
            scenario_id, zone_id = name[len("ground[") : -1].split(",", 1)
            ground_pairs.add((scenario_id, zone_id))

    for base_id in open_bases:
        base_plan[base_id]["mode"] = "open"
        base_plan[base_id]["drones"] = max(1, base_plan[base_id]["drones"])
        base_plan[base_id]["kits"] = max(1, base_plan[base_id]["kits"])

    for scenario_id in data["scenarios"]:
        for zone_id, zone in data["zones"].items():
            base_id = chosen.get((scenario_id, zone_id), "")
            if (scenario_id, zone_id) in ground_pairs or not base_id:
                dispatch[(scenario_id, zone_id)] = {
                    "mode": "ground",
                    "base_id": "",
                    "backup_base_id": "",
                    "priority": 1 if flag(zone, "priority_zone") else 2,
                    "line_no": 0,
                }
                continue
            backup = ""
            if flag(zone, "priority_zone") and not flag(data["scenarios"][scenario_id], "no_fly"):
                target = f(data["equity"][zone["equity_group"]], "response_target_min")
                backup_candidates = [
                    bid
                    for bid in open_bases
                    if bid != base_id
                    and base_zone_allowed(data, scenario_id, bid, zone_id)[0]
                    and corridor_operational(data, scenario_id, bid, zone_id)
                    and point_response_minutes(data, scenario_id, bid, zone_id, 0.0)
                    <= target + data["config"]["high_priority_backup_extra_minutes"]
                ]
                backup_candidates.sort(key=lambda bid: (point_response_minutes(data, scenario_id, bid, zone_id, 0.0), bid))
                backup = backup_candidates[0] if backup_candidates else ""
            dispatch[(scenario_id, zone_id)] = {
                "mode": "drone",
                "base_id": base_id,
                "backup_base_id": backup,
                "priority": 1 if flag(zone, "priority_zone") else 2,
                "line_no": 0,
            }

    provisioned = provision_bases(data, open_bases, dispatch)
    if provisioned is not None and plan_cost(data, provisioned) <= data["config"]["weekly_budget"] + 1e-7:
        base_plan = provisioned
    return {"base_plan": base_plan, "dispatch": dispatch}


def scenario_calls(data: dict[str, Any], scenario_id: str, zone_id: str) -> float:
    return f(data["zones"][zone_id], "base_calls_per_day") * f(data["scenarios"][scenario_id], "call_multiplier")


def corridor_key(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> tuple[str, str, str] | None:
    rule = corridor_rule(data, scenario_id, base_id, zone_id)
    if rule is None:
        return None
    return scenario_id, data["bases"][base_id]["region"], data["zones"][zone_id]["district"]


def corridor_cap(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> float:
    rule = corridor_rule(data, scenario_id, base_id, zone_id)
    return f(rule, "max_calls_per_day") if rule is not None else float("inf")


def corridor_operational(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> bool:
    rule = corridor_rule(data, scenario_id, base_id, zone_id)
    return rule is None or not flag(rule, "requires_weather_hardened") or flag(data["bases"][base_id], "weather_hardened")


def eligible_bases(data: dict[str, Any], scenario_id: str, zone_id: str, open_bases: set[str]) -> list[str]:
    candidates = []
    for base_id in open_bases:
        allowed, _reason = base_zone_allowed(data, scenario_id, base_id, zone_id)
        if allowed and corridor_operational(data, scenario_id, base_id, zone_id):
            candidates.append(base_id)
    return candidates


def build_dispatch(data: dict[str, Any], open_bases: set[str]) -> dict[tuple[str, str], dict[str, Any]]:
    dispatch: dict[tuple[str, str], dict[str, Any]] = {}
    used_corridor: dict[tuple[str, str, str], float] = defaultdict(float)
    for scenario_id, scenario in data["scenarios"].items():
        zones = sorted(
            data["zones"].items(),
            key=lambda item: (
                0 if flag(item[1], "priority_zone") else 1,
                -f(item[1], "base_calls_per_day") * f(item[1], "risk_weight"),
                item[0],
            ),
        )
        for zone_id, zone in zones:
            if flag(scenario, "no_fly"):
                dispatch[(scenario_id, zone_id)] = {
                    "mode": "ground",
                    "base_id": "",
                    "backup_base_id": "",
                    "priority": 1 if flag(zone, "priority_zone") else 2,
                    "line_no": 0,
                }
                continue
            candidates = eligible_bases(data, scenario_id, zone_id, open_bases)
            if not candidates:
                dispatch[(scenario_id, zone_id)] = {
                    "mode": "ground",
                    "base_id": "",
                    "backup_base_id": "",
                    "priority": 1 if flag(zone, "priority_zone") else 2,
                    "line_no": 0,
                }
                continue
            calls = scenario_calls(data, scenario_id, zone_id)
            feasible_candidates = []
            for base_id in candidates:
                key = corridor_key(data, scenario_id, base_id, zone_id)
                if key is not None and used_corridor[key] + calls > corridor_cap(data, scenario_id, base_id, zone_id) + 1e-7:
                    continue
                feasible_candidates.append(base_id)
            if not feasible_candidates:
                dispatch[(scenario_id, zone_id)] = {
                    "mode": "ground",
                    "base_id": "",
                    "backup_base_id": "",
                    "priority": 1 if flag(zone, "priority_zone") else 2,
                    "line_no": 0,
                }
                continue
            feasible_candidates.sort(
                key=lambda bid: (
                    distance_km(data, bid, zone_id) + 0.55 * corridor_extra_minutes(data, scenario_id, bid, zone_id),
                    f(data["bases"][bid], "launch_delay_min"),
                    bid,
                )
            )
            primary = feasible_candidates[0]
            key = corridor_key(data, scenario_id, primary, zone_id)
            if key is not None:
                used_corridor[key] += calls
            backup = ""
            if flag(zone, "priority_zone"):
                target = f(data["equity"][zone["equity_group"]], "response_target_min")
                backup_candidates = [
                    bid
                    for bid in feasible_candidates
                    if bid != primary
                    if f(data["bases"][bid], "launch_delay_min")
                    + 60.0
                    * distance_km(data, bid, zone_id)
                    / (data["config"]["base_drone_speed_kmph"] * f(scenario, "drone_speed_multiplier"))
                    + corridor_extra_minutes(data, scenario_id, bid, zone_id)
                    <= target + data["config"]["high_priority_backup_extra_minutes"]
                ]
                backup = backup_candidates[0] if backup_candidates else (feasible_candidates[1] if len(feasible_candidates) > 1 else "")
            dispatch[(scenario_id, zone_id)] = {
                "mode": "drone",
                "base_id": primary,
                "backup_base_id": backup,
                "priority": 1 if flag(zone, "priority_zone") else 2,
                "line_no": 0,
            }
    return dispatch


def provision_bases(data: dict[str, Any], open_bases: set[str], dispatch: dict[tuple[str, str], dict[str, Any]]) -> dict[str, dict[str, Any]] | None:
    config = data["config"]
    traffic: dict[tuple[str, str], list[tuple[str, float]]] = defaultdict(list)
    for (scenario_id, zone_id), row in dispatch.items():
        if row["mode"] != "drone":
            continue
        calls = f(data["zones"][zone_id], "base_calls_per_day") * f(data["scenarios"][scenario_id], "call_multiplier")
        traffic[(scenario_id, row["base_id"])].append((zone_id, calls))

    drones_by_base = {base_id: 0 for base_id in data["bases"]}
    kits_by_base = {base_id: 0 for base_id in data["bases"]}
    for base_id in open_bases:
        required_drones = 1
        required_kits = 1
        for scenario_id in data["scenarios"]:
            assigned = traffic.get((scenario_id, base_id), [])
            if assigned:
                arrival = sum(calls for _zone, calls in assigned) / config["daily_service_hours"]
                weighted_service = sum(calls * service_hours(data, scenario_id, base_id, zone_id) for zone_id, calls in assigned)
                mean_service = weighted_service / max(sum(calls for _zone, calls in assigned), 1e-9)
                required_drones = max(required_drones, math.ceil((arrival * mean_service) / config["max_queue_utilization"] + 1e-9))
                required_kits = max(
                    required_kits,
                    math.ceil(sum(calls for _zone, calls in assigned) * f(data["scenarios"][scenario_id], "kit_reserve_factor")),
                )
        base = data["bases"][base_id]
        if required_drones > int(float(base["max_drones"])) or required_kits > int(float(base["kit_capacity"])):
            return None
        drones_by_base[base_id] = required_drones
        kits_by_base[base_id] = required_kits

    # Spend spare drones where marginal congestion is most likely to hurt.
    spare = int(config["total_drones_available"]) - sum(drones_by_base.values())
    while spare > 0:
        candidates = [
            base_id
            for base_id in open_bases
            if drones_by_base[base_id] < int(float(data["bases"][base_id]["max_drones"]))
        ]
        if not candidates:
            break
        def load_score(base_id: str) -> tuple[float, str]:
            max_calls = 0.0
            for scenario_id in data["scenarios"]:
                max_calls = max(max_calls, sum(c for _z, c in traffic.get((scenario_id, base_id), [])))
            return (-max_calls / max(drones_by_base[base_id], 1), base_id)

        chosen = min(candidates, key=load_score)
        drones_by_base[chosen] += 1
        spare -= 1

    plan: dict[str, dict[str, Any]] = {}
    for base_id in data["bases"]:
        plan[base_id] = {
            "mode": "open" if base_id in open_bases else "closed",
            "drones": drones_by_base[base_id],
            "kits": kits_by_base[base_id],
            "line_no": 0,
        }
    return plan


def local_reassign(data: dict[str, Any], base_plan: dict[str, Any], dispatch: dict[tuple[str, str], dict[str, Any]]) -> dict[tuple[str, str], dict[str, Any]]:
    open_bases = {bid for bid, row in base_plan.items() if row["mode"] == "open"}
    improved = {key: dict(value) for key, value in dispatch.items()}
    for _ in range(2):
        for scenario_id, scenario in data["scenarios"].items():
            if flag(scenario, "no_fly"):
                continue
            for zone_id, zone in sorted(data["zones"].items(), key=lambda item: -f(item[1], "risk_weight") * f(item[1], "base_calls_per_day")):
                candidates = eligible_bases(data, scenario_id, zone_id, open_bases)
                if not candidates:
                    continue
                current = improved[(scenario_id, zone_id)]
                best_row = current
                best_value = float("inf")
                for base_id in candidates[:]:
                    trial = dict(current)
                    trial["mode"] = "drone"
                    trial["base_id"] = base_id
                    if flag(zone, "priority_zone"):
                        backups = [bid for bid in candidates if bid != base_id]
                        backups.sort(key=lambda bid: distance_km(data, bid, zone_id))
                        trial["backup_base_id"] = backups[0] if backups else ""
                    else:
                        trial["backup_base_id"] = ""
                    scratch = {key: dict(value) for key, value in improved.items()}
                    scratch[(scenario_id, zone_id)] = trial
                    score = validate_and_score({"base_plan": base_plan, "dispatch": scratch}, data)
                    value = score["objective"] + 500000.0 * score["error_count"]
                    if value < best_value:
                        best_value = value
                        best_row = trial
                improved[(scenario_id, zone_id)] = best_row
    return improved


def plan_cost(data: dict[str, Any], base_plan: dict[str, dict[str, Any]]) -> float:
    total = 0.0
    config = data["config"]
    for base_id, row in base_plan.items():
        if row["mode"] == "open":
            total += f(data["bases"][base_id], "fixed_cost")
            total += row["drones"] * config["drone_weekly_cost"]
            total += row["kits"] * config["kit_unit_cost"]
    return total


def region_ok(data: dict[str, Any], open_bases: set[str], base_plan: dict[str, dict[str, Any]]) -> bool:
    region_open = defaultdict(int)
    region_drones = defaultdict(int)
    for base_id in open_bases:
        region = data["bases"][base_id]["region"]
        region_open[region] += 1
        region_drones[region] += base_plan[base_id]["drones"]
    for region, row in data["region_staffing"].items():
        if region_open[region] > int(float(row["max_open_bases"])):
            return False
        if region_drones[region] > int(float(row["max_drones"])):
            return False
    return True


def solve(data: dict[str, Any], time_limit: float, env_dir: Path = DEFAULT_ENV_DIR) -> tuple[dict[str, Any], dict[str, Any]]:
    start_time = time.time()
    base_ids = list(data["bases"])
    best_plan: dict[str, Any] | None = None
    best_eval: dict[str, Any] | None = None
    checked = 0
    feasible_seen = 0

    model_plan = model_guided_policy(data, env_dir, time_limit)
    if model_plan is not None:
        improved_dispatch = local_reassign(data, model_plan["base_plan"], model_plan["dispatch"])
        model_plan = {"base_plan": model_plan["base_plan"], "dispatch": improved_dispatch}
        model_eval = validate_and_score(model_plan, data)
        checked += 1
        if model_eval["feasible"]:
            feasible_seen += 1
        best_plan = model_plan
        best_eval = model_eval

    for size in range(int(data["config"]["min_open_bases"]), int(data["config"]["max_open_bases"]) + 1):
        for combo in itertools.combinations(base_ids, size):
            if time.time() - start_time > max(time_limit - 1.0, 1.0):
                break
            open_bases = set(combo)
            dispatch = build_dispatch(data, open_bases)
            base_plan = provision_bases(data, open_bases, dispatch)
            if base_plan is None:
                continue
            if plan_cost(data, base_plan) > data["config"]["weekly_budget"] + 1e-7:
                continue
            if not region_ok(data, open_bases, base_plan):
                continue
            payload = {"base_plan": base_plan, "dispatch": dispatch}
            evaluation = validate_and_score(payload, data)
            checked += 1
            if evaluation["feasible"]:
                feasible_seen += 1
            value = evaluation["objective"] + 500000.0 * evaluation["error_count"]
            incumbent_value = float("inf") if best_eval is None else best_eval["objective"] + 500000.0 * best_eval["error_count"]
            if value < incumbent_value:
                best_plan = payload
                best_eval = evaluation
        if time.time() - start_time > max(time_limit - 1.0, 1.0):
            break

    if best_plan is None or best_eval is None:
        raise RuntimeError("No candidate policy could be constructed")
    summary = {
        "status": "heuristic_complete" if time.time() - start_time <= time_limit else "time_limited",
        "candidate_policies_checked": checked,
        "feasible_policies_seen": feasible_seen,
        "objective": best_eval["objective"],
        "best_bound": None,
        "runtime_seconds": time.time() - start_time,
    }
    return best_plan, summary


def write_solution(path: Path, plan: dict[str, Any], data: dict[str, Any]) -> None:
    rows: list[dict[str, Any]] = []
    for base_id in data["bases"]:
        base = plan["base_plan"][base_id]
        rows.append(
            {
                "row_type": "base",
                "scenario_id": "",
                "zone_id": "",
                "base_id": base_id,
                "backup_base_id": "",
                "drones": base["drones"],
                "kits": base["kits"],
                "mode": base["mode"],
                "priority": "",
            }
        )
    for scenario_id in data["scenarios"]:
        for zone_id in data["zones"]:
            row = plan["dispatch"][(scenario_id, zone_id)]
            rows.append(
                {
                    "row_type": "dispatch",
                    "scenario_id": scenario_id,
                    "zone_id": zone_id,
                    "base_id": row["base_id"],
                    "backup_base_id": row["backup_base_id"],
                    "drones": "",
                    "kits": "",
                    "mode": row["mode"],
                    "priority": row["priority"],
                }
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reference heuristic for naloxone drone response network.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/naloxone_drone_response_network_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    data = load_data(args.env_dir)
    plan, summary = solve(data, args.time_limit, args.env_dir)
    write_solution(args.output, plan, data)
    summary["solution_path"] = str(args.output)
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

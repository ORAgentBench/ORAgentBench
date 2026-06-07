#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "naloxone_drone_response_network"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = [
    "row_type",
    "scenario_id",
    "zone_id",
    "base_id",
    "backup_base_id",
    "drones",
    "kits",
    "mode",
    "priority",
]
EPS = 1e-7


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def flag(row: dict[str, str], key: str) -> bool:
    return i(row, key) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    bases = {row["base_id"]: row for row in read_csv(data_dir / "candidate_bases.csv")}
    zones = {row["zone_id"]: row for row in read_csv(data_dir / "demand_zones.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    equity = {row["equity_group"]: row for row in read_csv(data_dir / "equity_requirements.csv")}
    ground_capacity = {
        (row["scenario_id"], row["district"]): f(row, "max_ground_calls_per_day")
        for row in read_csv(data_dir / "district_ground_capacity.csv")
    }
    region_staffing = {row["region"]: row for row in read_csv(data_dir / "base_region_staffing.csv")}
    corridor_rules: dict[tuple[str, str, str], dict[str, str]] = {}
    for row in read_csv(data_dir / "air_corridor_rules.csv"):
        corridor_rules[(row["scenario_id"], row["origin_region"], row["destination_district"])] = row
    exceptions: dict[tuple[str, str, str], bool] = {}
    for row in read_csv(data_dir / "base_zone_exceptions.csv"):
        exceptions[(row["scenario_id"], row["base_id"], row["zone_id"])] = flag(row, "allowed")
    return {
        "config": config,
        "bases": bases,
        "zones": zones,
        "scenarios": scenarios,
        "equity": equity,
        "ground_capacity": ground_capacity,
        "region_staffing": region_staffing,
        "corridor_rules": corridor_rules,
        "exceptions": exceptions,
    }


def parse_int_text(text: str, line_no: int, field: str, errors: list[str]) -> int | None:
    try:
        value = int(float(text))
    except Exception:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    try:
        if abs(float(text) - value) > EPS:
            errors.append(f"Line {line_no}: {field} must be an integer")
            return None
    except Exception:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    return value


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    base_plan: dict[str, dict[str, Any]] = {}
    dispatch: dict[tuple[str, str], dict[str, Any]] = {}

    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            scenario_id = (row.get("scenario_id") or "").strip()
            zone_id = (row.get("zone_id") or "").strip()
            base_id = (row.get("base_id") or "").strip()
            backup_base_id = (row.get("backup_base_id") or "").strip()
            drones_text = (row.get("drones") or "").strip()
            kits_text = (row.get("kits") or "").strip()
            mode = (row.get("mode") or "").strip().lower()
            priority_text = (row.get("priority") or "").strip()

            if row_type == "base":
                if scenario_id or zone_id or backup_base_id or priority_text:
                    errors.append(f"Line {line_no}: base rows must leave scenario, zone, backup, and priority blank")
                if base_id not in data["bases"]:
                    errors.append(f"Line {line_no}: unknown base_id {base_id}")
                    continue
                if base_id in base_plan:
                    errors.append(f"Line {line_no}: duplicate base row for {base_id}")
                    continue
                if mode not in {"open", "closed"}:
                    errors.append(f"Line {line_no}: base mode must be open or closed")
                    continue
                drones = parse_int_text(drones_text, line_no, "drones", errors)
                kits = parse_int_text(kits_text, line_no, "kits", errors)
                if drones is None or kits is None:
                    continue
                if drones < 0 or kits < 0:
                    errors.append(f"Line {line_no}: drones and kits must be nonnegative")
                    continue
                base_plan[base_id] = {
                    "mode": mode,
                    "drones": drones,
                    "kits": kits,
                    "line_no": line_no,
                }
            elif row_type == "dispatch":
                if drones_text or kits_text:
                    errors.append(f"Line {line_no}: dispatch rows must leave drones and kits blank")
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if zone_id not in data["zones"]:
                    errors.append(f"Line {line_no}: unknown zone_id {zone_id}")
                    continue
                key = (scenario_id, zone_id)
                if key in dispatch:
                    errors.append(f"Line {line_no}: duplicate dispatch row for {scenario_id}/{zone_id}")
                    continue
                if mode not in {"drone", "ground"}:
                    errors.append(f"Line {line_no}: dispatch mode must be drone or ground")
                    continue
                priority = parse_int_text(priority_text, line_no, "priority", errors)
                if priority is None:
                    continue
                if priority < 1 or priority > 3:
                    errors.append(f"Line {line_no}: priority must be 1, 2, or 3")
                    continue
                dispatch[key] = {
                    "mode": mode,
                    "base_id": base_id,
                    "backup_base_id": backup_base_id,
                    "priority": priority,
                    "line_no": line_no,
                }
            else:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")

    missing_bases = sorted(set(data["bases"]) - set(base_plan))
    if missing_bases:
        errors.append(f"Missing base rows: {missing_bases[:8]}")
    for scenario_id in data["scenarios"]:
        for zone_id in data["zones"]:
            if (scenario_id, zone_id) not in dispatch:
                errors.append(f"Missing dispatch row for {scenario_id}/{zone_id}")
    return {"base_plan": base_plan, "dispatch": dispatch}, errors


def distance_km(data: dict[str, Any], base_id: str, zone_id: str) -> float:
    base = data["bases"][base_id]
    zone = data["zones"][zone_id]
    return 1.18 * math.hypot(f(base, "x_km") - f(zone, "x_km"), f(base, "y_km") - f(zone, "y_km"))


def exception_allows(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> bool | None:
    exceptions = data["exceptions"]
    if (scenario_id, base_id, zone_id) in exceptions:
        return exceptions[(scenario_id, base_id, zone_id)]
    if ("ALL", base_id, zone_id) in exceptions:
        return exceptions[("ALL", base_id, zone_id)]
    return None


def base_zone_allowed(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> tuple[bool, str]:
    scenario = data["scenarios"][scenario_id]
    if flag(scenario, "no_fly"):
        return False, "scenario is no-fly"
    override = exception_allows(data, scenario_id, base_id, zone_id)
    if override is False:
        return False, "base-zone exception forbids this flight"
    base = data["bases"][base_id]
    if f(scenario, "weather_severity") >= 2 and not flag(base, "weather_hardened"):
        return False, "severe scenario requires a weather-hardened base"
    if distance_km(data, base_id, zone_id) > f(base, "range_km") + EPS:
        return False, "zone is outside base range"
    return True, "eligible"


def corridor_rule(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> dict[str, str] | None:
    base = data["bases"][base_id]
    zone = data["zones"][zone_id]
    key = (scenario_id, base["region"], zone["district"])
    if key in data["corridor_rules"]:
        return data["corridor_rules"][key]
    return data["corridor_rules"].get(("ALL", base["region"], zone["district"]))


def corridor_extra_minutes(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> float:
    rule = corridor_rule(data, scenario_id, base_id, zone_id)
    return f(rule, "extra_minutes") if rule else 0.0


def erlang_c_wait_hours(arrival_rate: float, mean_service_hours: float, servers: int) -> tuple[float, float]:
    if arrival_rate <= EPS or mean_service_hours <= EPS:
        return 0.0, 0.0
    traffic = arrival_rate * mean_service_hours
    rho = traffic / max(servers, 1)
    if servers <= 0 or rho >= 1.0:
        return float("inf"), rho
    sum_terms = sum((traffic**n) / math.factorial(n) for n in range(servers))
    last = (traffic**servers) / (math.factorial(servers) * (1.0 - rho))
    erlang_c = last / (sum_terms + last)
    wait = erlang_c * mean_service_hours / (servers * (1.0 - rho))
    return wait, rho


def point_response_minutes(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str, wait_hours: float = 0.0) -> float:
    scenario = data["scenarios"][scenario_id]
    base = data["bases"][base_id]
    speed = data["config"]["base_drone_speed_kmph"] * f(scenario, "drone_speed_multiplier")
    one_way = 60.0 * distance_km(data, base_id, zone_id) / max(speed, EPS)
    return f(base, "launch_delay_min") + one_way + corridor_extra_minutes(data, scenario_id, base_id, zone_id) + 60.0 * max(wait_hours, 0.0)


def service_hours(data: dict[str, Any], scenario_id: str, base_id: str, zone_id: str) -> float:
    scenario = data["scenarios"][scenario_id]
    speed = data["config"]["base_drone_speed_kmph"] * f(scenario, "drone_speed_multiplier")
    round_trip = 120.0 * distance_km(data, base_id, zone_id) / max(speed, EPS)
    minutes = round_trip + corridor_extra_minutes(data, scenario_id, base_id, zone_id) + data["config"]["service_minutes_at_scene"] + data["config"]["reload_minutes"]
    return minutes / 60.0


def validate_and_score(plan: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    config = data["config"]
    base_plan = plan["base_plan"]
    dispatch = plan["dispatch"]
    open_bases = {bid for bid, row in base_plan.items() if row["mode"] == "open"}

    if not (config["min_open_bases"] <= len(open_bases) <= config["max_open_bases"]):
        errors.append(f"Open base count {len(open_bases)} is outside allowed range")

    total_drones = 0
    total_cost = 0.0
    region_open = defaultdict(int)
    region_drones = defaultdict(int)
    for base_id, row in base_plan.items():
        base = data["bases"][base_id]
        drones = int(row["drones"])
        kits = int(row["kits"])
        if row["mode"] == "closed" and (drones or kits):
            errors.append(f"Closed base {base_id} cannot hold drones or kits")
        if row["mode"] == "open":
            if drones <= 0:
                errors.append(f"Open base {base_id} must stage at least one drone")
            if drones > i(base, "max_drones"):
                errors.append(f"Base {base_id} exceeds max_drones")
            if kits > i(base, "kit_capacity"):
                errors.append(f"Base {base_id} exceeds kit capacity")
            region_open[base["region"]] += 1
            region_drones[base["region"]] += drones
            total_cost += f(base, "fixed_cost")
            total_cost += drones * config["drone_weekly_cost"]
            total_cost += kits * config["kit_unit_cost"]
        total_drones += drones

    if total_drones > config["total_drones_available"]:
        errors.append(f"Total drones {total_drones} exceeds available fleet")
    if total_cost > config["weekly_budget"] + EPS:
        errors.append(f"Weekly cost {total_cost:.2f} exceeds budget {config['weekly_budget']:.2f}")
    for region, limits in data["region_staffing"].items():
        if region_open[region] > i(limits, "max_open_bases"):
            errors.append(f"Region {region} exceeds open-base staffing limit")
        if region_drones[region] > i(limits, "max_drones"):
            errors.append(f"Region {region} exceeds drone staffing limit")

    scenario_base_zone_calls: dict[tuple[str, str], list[tuple[str, float]]] = defaultdict(list)
    scenario_corridor_calls = defaultdict(float)
    scenario_ground_calls = defaultdict(float)
    scenario_group = defaultdict(lambda: defaultdict(lambda: {"calls": 0.0, "fast": 0.0}))
    scenario_group_tail = defaultdict(lambda: defaultdict(lambda: {"calls": 0.0, "fast": 0.0}))
    scenario_total_calls = defaultdict(float)
    scenario_ground_total = defaultdict(float)

    for (scenario_id, zone_id), row in dispatch.items():
        scenario = data["scenarios"][scenario_id]
        zone = data["zones"][zone_id]
        calls = f(zone, "base_calls_per_day") * f(scenario, "call_multiplier")
        scenario_total_calls[scenario_id] += calls
        priority_required = 1 if flag(zone, "priority_zone") else 2
        if row["priority"] > priority_required + 1:
            errors.append(f"{scenario_id}/{zone_id} priority is too low for its public-health tier")

        if row["mode"] == "ground":
            if row["base_id"] or row["backup_base_id"]:
                errors.append(f"{scenario_id}/{zone_id}: ground dispatch must leave base fields blank")
            scenario_ground_calls[(scenario_id, zone["district"])] += calls
            scenario_ground_total[scenario_id] += calls
        else:
            base_id = row["base_id"]
            backup = row["backup_base_id"]
            if base_id not in open_bases:
                errors.append(f"{scenario_id}/{zone_id}: drone dispatch uses unopened base {base_id}")
            else:
                allowed, reason = base_zone_allowed(data, scenario_id, base_id, zone_id)
                if not allowed:
                    errors.append(f"{scenario_id}/{zone_id}: primary base {base_id} not eligible ({reason})")
                rule = corridor_rule(data, scenario_id, base_id, zone_id)
                if rule is not None:
                    if flag(rule, "requires_weather_hardened") and not flag(data["bases"][base_id], "weather_hardened"):
                        errors.append(f"{scenario_id}/{zone_id}: corridor requires a weather-hardened base")
                    corridor_key = (scenario_id, data["bases"][base_id]["region"], zone["district"])
                    scenario_corridor_calls[corridor_key] += calls
                scenario_base_zone_calls[(scenario_id, base_id)].append((zone_id, calls))
            if flag(zone, "priority_zone") and not flag(scenario, "no_fly"):
                if backup not in open_bases:
                    errors.append(f"{scenario_id}/{zone_id}: high-priority drone dispatch requires open backup base")
                elif backup == base_id:
                    errors.append(f"{scenario_id}/{zone_id}: backup base must differ from primary")
                else:
                    allowed, reason = base_zone_allowed(data, scenario_id, backup, zone_id)
                    if not allowed:
                        errors.append(f"{scenario_id}/{zone_id}: backup base {backup} not eligible ({reason})")

    for (scenario_id, district), used in scenario_ground_calls.items():
        cap = data["ground_capacity"].get((scenario_id, district), 0.0)
        if used > cap + EPS:
            errors.append(f"{scenario_id}/{district}: ground fallback calls {used:.3f} exceed capacity {cap:.3f}")
    corridor_utilization: dict[str, float] = {}
    for (scenario_id, origin_region, destination_district), used in scenario_corridor_calls.items():
        scenario_rule = data["corridor_rules"].get((scenario_id, origin_region, destination_district))
        rule = scenario_rule or data["corridor_rules"].get(("ALL", origin_region, destination_district))
        if rule is None:
            continue
        cap = f(rule, "max_calls_per_day")
        corridor_utilization[f"{scenario_id}:{origin_region}->{destination_district}"] = used / max(cap, EPS)
        if used > cap + EPS:
            errors.append(
                f"{scenario_id}/{origin_region}->{destination_district}: drone corridor calls {used:.3f} exceed capacity {cap:.3f}"
            )
    for scenario_id, scenario in data["scenarios"].items():
        if not flag(scenario, "no_fly") and scenario_total_calls[scenario_id] > EPS:
            share = scenario_ground_total[scenario_id] / scenario_total_calls[scenario_id]
            if share > config["max_ground_share_flyable"] + EPS:
                errors.append(f"{scenario_id}: ground fallback share {share:.3f} exceeds flyable-scenario limit")

    wait_by_base_scenario: dict[tuple[str, str], tuple[float, float]] = {}
    kit_need_by_base_scenario: dict[tuple[str, str], float] = {}
    for scenario_id in data["scenarios"]:
        scenario = data["scenarios"][scenario_id]
        for base_id in data["bases"]:
            assigned = scenario_base_zone_calls.get((scenario_id, base_id), [])
            if not assigned:
                wait_by_base_scenario[(scenario_id, base_id)] = (0.0, 0.0)
                kit_need_by_base_scenario[(scenario_id, base_id)] = 0.0
                continue
            drones = base_plan.get(base_id, {}).get("drones", 0)
            arrival_rate = sum(calls for _zone, calls in assigned) / config["daily_service_hours"]
            weighted_service = sum(calls * service_hours(data, scenario_id, base_id, zone) for zone, calls in assigned)
            mean_service = weighted_service / max(sum(calls for _zone, calls in assigned), EPS)
            wait, rho = erlang_c_wait_hours(arrival_rate, mean_service, int(drones))
            wait_by_base_scenario[(scenario_id, base_id)] = (wait, rho)
            if not math.isfinite(wait) or rho > config["max_queue_utilization"] + EPS:
                errors.append(f"{scenario_id}/{base_id}: queue utilization {rho:.3f} exceeds limit")
            kits_required = sum(calls for _zone, calls in assigned) * f(scenario, "kit_reserve_factor")
            kit_need_by_base_scenario[(scenario_id, base_id)] = kits_required
            if base_plan.get(base_id, {}).get("kits", 0) + EPS < kits_required:
                errors.append(f"{scenario_id}/{base_id}: staged kits below scenario reserve need {kits_required:.2f}")

    scenario_avg_response: dict[str, float] = {}
    scenario_mortality: dict[str, float] = {}
    scenario_ground_share: dict[str, float] = {}
    scenario_equity_gap: dict[str, float] = {}
    response_by_pair: dict[tuple[str, str], float] = {}

    for scenario_id, scenario in data["scenarios"].items():
        weighted_response = 0.0
        weighted_calls = 0.0
        mortality = 0.0
        group_stats = defaultdict(lambda: {"calls": 0.0, "fast": 0.0})
        for zone_id, zone in data["zones"].items():
            calls = f(zone, "base_calls_per_day") * f(scenario, "call_multiplier")
            risk_calls = calls * f(zone, "risk_weight")
            row = dispatch.get((scenario_id, zone_id))
            if row is None:
                response = f(zone, "baseline_ems_min") * f(scenario, "ground_time_multiplier")
            elif row["mode"] == "ground" or flag(scenario, "no_fly"):
                response = f(zone, "baseline_ems_min") * f(scenario, "ground_time_multiplier")
            else:
                wait, _rho = wait_by_base_scenario.get((scenario_id, row["base_id"]), (0.0, 0.0))
                response = point_response_minutes(data, scenario_id, row["base_id"], zone_id, wait)
                backup = row["backup_base_id"]
                if flag(zone, "priority_zone") and backup in open_bases:
                    backup_response = point_response_minutes(data, scenario_id, backup, zone_id, 0.0)
                    target = f(data["equity"][zone["equity_group"]], "response_target_min")
                    if backup_response > target + config["high_priority_backup_extra_minutes"] + EPS:
                        errors.append(f"{scenario_id}/{zone_id}: backup response is too slow")
            response_by_pair[(scenario_id, zone_id)] = response
            weighted_response += risk_calls * response
            weighted_calls += risk_calls
            mortality += risk_calls * (1.0 - math.exp(-config["death_risk_decay_per_minute"] * max(response - 4.0, 0.0)))
            req = data["equity"][zone["equity_group"]]
            group_stats[zone["equity_group"]]["calls"] += calls
            if response <= f(req, "response_target_min") + EPS:
                group_stats[zone["equity_group"]]["fast"] += calls
        scenario_avg_response[scenario_id] = weighted_response / max(weighted_calls, EPS)
        scenario_mortality[scenario_id] = mortality
        scenario_ground_share[scenario_id] = scenario_ground_total[scenario_id] / max(scenario_total_calls[scenario_id], EPS)
        max_gap = 0.0
        for group, req in data["equity"].items():
            calls = group_stats[group]["calls"]
            fast_share = group_stats[group]["fast"] / max(calls, EPS)
            required = f(req, "tail_min_fast_share") if f(scenario, "weather_severity") >= 1 else f(req, "min_fast_share")
            if fast_share + EPS < required:
                errors.append(f"{scenario_id}/equity {group}: fast share {fast_share:.3f} below required {required:.3f}")
            max_gap = max(max_gap, max(0.0, required - fast_share))
        scenario_equity_gap[scenario_id] = max_gap

    probabilities = {sid: f(row, "probability") for sid, row in data["scenarios"].items()}
    expected_response = sum(probabilities[sid] * scenario_avg_response[sid] for sid in data["scenarios"])
    expected_mortality = sum(probabilities[sid] * scenario_mortality[sid] for sid in data["scenarios"])
    expected_ground_share = sum(probabilities[sid] * scenario_ground_share[sid] for sid in data["scenarios"])
    expected_equity_gap = sum(probabilities[sid] * scenario_equity_gap[sid] for sid in data["scenarios"])
    worst_responses = sorted(scenario_avg_response.values(), reverse=True)[: int(config["tail_scenario_count"])]
    tail_response = sum(worst_responses) / max(len(worst_responses), 1)

    weights = config["weights"]
    objective = (
        weights["weekly_cost"] * total_cost
        + weights["expected_response_minutes"] * expected_response
        + weights["tail_response_minutes"] * tail_response
        + weights["mortality_risk"] * expected_mortality
        + weights["equity_gap"] * expected_equity_gap
        + weights["ground_fallback"] * expected_ground_share
    )
    if errors:
        objective += weights["unserved_penalty"] * len(errors)

    return {
        "feasible": not errors,
        "errors": errors[:100],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": total_cost,
        "expected_response_minutes": expected_response,
        "tail_response_minutes": tail_response,
        "expected_mortality_risk": expected_mortality,
        "expected_ground_share": expected_ground_share,
        "expected_equity_gap": expected_equity_gap,
        "scenario_avg_response_minutes": scenario_avg_response,
        "scenario_ground_share": scenario_ground_share,
        "scenario_equity_gap": scenario_equity_gap,
        "max_queue_utilization": max((rho for _wait, rho in wait_by_base_scenario.values()), default=0.0),
        "max_corridor_utilization": max(corridor_utilization.values(), default=0.0),
        "binding_corridors": sorted(
            [key for key, value in corridor_utilization.items() if value >= 0.85]
        )[:12],
        "open_bases": sorted(open_bases),
        "total_drones": total_drones,
    }


def evaluate_solution(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    parsed, parse_errors = parse_solution(solution_path, data)
    if parse_errors:
        return {
            "feasible": False,
            "errors": parse_errors[:100],
            "error_count": len(parse_errors),
            "objective": float("inf"),
        }
    return validate_and_score(parsed, data)


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate a naloxone drone response network solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    payload = evaluate_solution(args.solution, args.env_dir)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "green_port_berth_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-8
SOLUTION_COLUMNS = [
    "vessel_id",
    "berth_id",
    "start_hour",
    "crane_count",
    "power_mode",
    "ops_connector",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def to_bool(value: str | int | float | None) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    vessels = {row["vessel_id"]: row for row in read_csv(data_dir / "vessels.csv")}
    berths = {row["berth_id"]: row for row in read_csv(data_dir / "berths.csv")}
    handling = {
        (row["vessel_id"], i(row, "crane_count")): row
        for row in read_csv(data_dir / "handling_options.csv")
    }
    connectors = {row["connector_id"]: row for row in read_csv(data_dir / "ops_connectors.csv")}
    stage_patterns: dict[int, list[dict[str, str]]] = defaultdict(list)
    for row in read_csv(data_dir / "handling_stage_patterns.csv"):
        stage_patterns[i(row, "duration_hours")].append(row)
    for rows in stage_patterns.values():
        rows.sort(key=lambda item: i(item, "stage_order"))
    tide_by_vessel: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in read_csv(data_dir / "tide_windows.csv"):
        tide_by_vessel[row["vessel_id"]].append(row)
    return {
        "config": config,
        "vessels": vessels,
        "berths": berths,
        "handling": handling,
        "connectors": connectors,
        "crane_caps": read_csv(data_dir / "crane_pool_capacity.csv"),
        "stage_patterns": stage_patterns,
        "adjacent_crane_interference": read_csv(data_dir / "adjacent_crane_interference.csv"),
        "crane_reposition_buffers": read_csv(data_dir / "crane_reposition_buffers.csv"),
        "yard_caps": read_csv(data_dir / "yard_block_capacity.csv"),
        "tide_by_vessel": tide_by_vessel,
        "tug_windows": read_csv(data_dir / "tug_windows.csv"),
        "separation": read_csv(data_dir / "separation_rules.csv"),
        "service_commitments": read_csv(data_dir / "service_commitments.csv"),
    }


def parse_int_strict(value: str, label: str, errors: list[str], context: str) -> int | None:
    stripped = value.strip()
    if not stripped or not stripped.lstrip("-").isdigit():
        errors.append(f"{context}: {label} must be an integer")
        return None
    return int(stripped)


def parse_solution(solution_path: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    rows_by_vessel: dict[str, dict[str, str]] = {}
    errors: list[str] = []
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS:
            return rows_by_vessel, [f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in SOLUTION_COLUMNS):
                continue
            vessel_id = (row.get("vessel_id") or "").strip()
            if not vessel_id:
                errors.append(f"Line {line_no}: missing vessel_id")
                continue
            if vessel_id in rows_by_vessel:
                errors.append(f"Line {line_no}: duplicate vessel_id {vessel_id}")
                continue
            rows_by_vessel[vessel_id] = {
                "vessel_id": vessel_id,
                "berth_id": (row.get("berth_id") or "").strip(),
                "start_hour": (row.get("start_hour") or "").strip(),
                "crane_count": (row.get("crane_count") or "").strip(),
                "power_mode": (row.get("power_mode") or "").strip().lower(),
                "ops_connector": (row.get("ops_connector") or "").strip(),
                "_line_no": str(line_no),
            }
    return rows_by_vessel, errors


def interval(start: int, duration: int) -> tuple[int, int]:
    return start, start + duration


def overlaps(left: tuple[int, int], right: tuple[int, int]) -> bool:
    return min(left[1], right[1]) - max(left[0], right[0]) > EPS


def connector_covers(connector: dict[str, str], berth_id: str) -> bool:
    return berth_id in {token.strip() for token in connector["covered_berths"].split("|") if token.strip()}


def connector_in_outage(connector: dict[str, str], start: int, end: int) -> bool:
    outage_start = i(connector, "outage_start_hour")
    outage_end = i(connector, "outage_end_hour")
    if outage_start < 0 or outage_end < 0:
        return False
    return overlaps((start, end), (outage_start, outage_end))


def connector_buffer_conflict(
    left: dict[str, Any],
    right: dict[str, Any],
    connector: dict[str, str],
) -> bool:
    buffer = i(connector, "switch_buffer_hours")
    return not (left["end"] + buffer <= right["start"] or right["end"] + buffer <= left["start"])


def tide_start_allowed(vessel_id: str, start: int, data: dict[str, Any]) -> bool:
    windows = data["tide_by_vessel"].get(vessel_id, [])
    if not windows:
        return True
    return any(i(row, "earliest_start") <= start <= i(row, "latest_start") for row in windows)


def active_in_hour(assignment: dict[str, Any], hour: int) -> bool:
    return assignment["start"] <= hour < assignment["end"]


def stage_rows_for_duration(duration: int, data: dict[str, Any]) -> list[dict[str, str]]:
    return list(data["stage_patterns"].get(duration, []))


def stage_duration_valid(duration: int, data: dict[str, Any]) -> bool:
    rows = stage_rows_for_duration(duration, data)
    return bool(rows) and sum(i(row, "phase_hours") for row in rows) == duration


def active_stage(assignment: dict[str, Any], hour: int, data: dict[str, Any]) -> dict[str, str]:
    elapsed = hour - assignment["start"]
    cursor = 0
    for row in stage_rows_for_duration(assignment["duration"], data):
        cursor += i(row, "phase_hours")
        if elapsed < cursor:
            return row
    raise ValueError(f"No handling stage for {assignment['vessel_id']} at hour {hour}")


def stage_move_rate(assignment: dict[str, Any], hour: int, data: dict[str, Any]) -> float:
    stage = active_stage(assignment, hour, data)
    return f(assignment["vessel"], "moves") * f(stage, "move_share") / f(stage, "phase_hours")


def stage_reefer_load(assignment: dict[str, Any], hour: int, data: dict[str, Any]) -> float:
    stage = active_stage(assignment, hour, data)
    return f(assignment["vessel"], "reefer_plugs") * f(stage, "reefer_multiplier")


def stage_crane_interference(assignment: dict[str, Any], hour: int, data: dict[str, Any]) -> float:
    stage = active_stage(assignment, hour, data)
    return assignment["crane_count"] * f(stage, "crane_interference_factor")


def selected_cost(assignment: dict[str, Any], data: dict[str, Any]) -> dict[str, float]:
    vessel = assignment["vessel"]
    berth = assignment["berth"]
    handling = assignment["handling"]
    costs = data["config"]["costs"]
    duration = assignment["duration"]
    wait_hours = max(0, assignment["start"] - i(vessel, "eta_hour"))
    delay_hours = max(0, assignment["end"] - i(vessel, "due_hour"))
    terms = {
        "waiting": wait_hours * f(vessel, "priority_weight") * float(costs["wait_cost_per_hour"]),
        "tardiness": delay_hours * f(vessel, "priority_weight") * float(costs["tardiness_cost_per_hour"]),
        "handling": f(handling, "handling_cost"),
        "crane_energy": assignment["crane_count"] * duration * float(costs["crane_energy_cost_per_crane_hour"]),
        "berth_deviation": abs(i(berth, "position_index") - i(vessel, "preferred_berth_position"))
        * f(vessel, "priority_weight")
        * float(costs["berth_deviation_cost"]),
        "diesel_energy": 0.0,
        "shore_power": 0.0,
    }
    if assignment["power_mode"] == "diesel":
        terms["diesel_energy"] = duration * (
            f(vessel, "diesel_cost_per_hour")
            + f(vessel, "diesel_co2_ton_per_hour") * float(costs["diesel_carbon_tax_per_ton"])
        )
    else:
        terms["shore_power"] = (
            duration * (f(vessel, "power_kw") / 1000.0) * float(costs["electricity_cost_per_mwh"])
            + float(costs["shore_power_hookup_cost"])
        )
    return terms


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    vessels = data["vessels"]
    berths = data["berths"]
    connectors = data["connectors"]
    handling = data["handling"]
    rows_by_vessel, errors = parse_solution(solution_path)
    objective_terms: dict[str, float] = defaultdict(float)

    unknown = sorted(set(rows_by_vessel) - set(vessels))
    missing = sorted(set(vessels) - set(rows_by_vessel))
    if unknown:
        errors.append(f"Unknown vessel IDs: {', '.join(unknown)}")
    if missing:
        errors.append(f"Missing vessel IDs: {', '.join(missing)}")

    assignments: dict[str, dict[str, Any]] = {}
    horizon = int(config["planning_horizon_hours"])
    for vessel_id in sorted(set(rows_by_vessel) & set(vessels)):
        row = rows_by_vessel[vessel_id]
        context = f"{vessel_id} line {row['_line_no']}"
        vessel = vessels[vessel_id]
        berth_id = row["berth_id"]
        if berth_id not in berths:
            errors.append(f"{context}: unknown berth_id {berth_id}")
            continue
        berth = berths[berth_id]
        start = parse_int_strict(row["start_hour"], "start_hour", errors, context)
        crane_count = parse_int_strict(row["crane_count"], "crane_count", errors, context)
        if start is None or crane_count is None:
            continue
        option = handling.get((vessel_id, crane_count))
        if option is None:
            errors.append(f"{context}: crane_count {crane_count} is not an allowed handling option")
            continue
        duration = i(option, "duration_hours")
        if not stage_duration_valid(duration, data):
            errors.append(f"{context}: no valid handling stage pattern for duration {duration}")
            continue
        end = start + duration
        if start < i(vessel, "eta_hour"):
            errors.append(f"{context}: start_hour is earlier than eta_hour")
        if end > horizon:
            errors.append(f"{context}: service ends after the planning horizon")
        if f(vessel, "length_m") > f(berth, "length_limit_m") + EPS:
            errors.append(f"{context}: vessel length exceeds {berth_id} limit")
        if f(vessel, "draft_m") > f(berth, "draft_limit_m") + EPS:
            errors.append(f"{context}: vessel draft exceeds {berth_id} limit")
        if not tide_start_allowed(vessel_id, start, data):
            errors.append(f"{context}: start_hour violates listed tide windows")

        power_mode = row["power_mode"]
        connector_id = row["ops_connector"]
        if power_mode not in {"diesel", "shore_power"}:
            errors.append(f"{context}: power_mode must be diesel or shore_power")
            continue
        if power_mode == "diesel":
            if connector_id:
                errors.append(f"{context}: diesel mode must leave ops_connector blank")
        else:
            if not connector_id:
                errors.append(f"{context}: shore_power mode requires an ops_connector")
                continue
            if not to_bool(vessel["ops_capable"]):
                errors.append(f"{context}: vessel is not shore-power capable")
                continue
            if connector_id not in connectors:
                errors.append(f"{context}: unknown ops_connector {connector_id}")
                continue
            connector = connectors[connector_id]
            if not connector_covers(connector, berth_id):
                errors.append(f"{context}: connector {connector_id} cannot reach berth {berth_id}")
            if f(vessel, "power_kw") > f(connector, "max_power_kw") + EPS:
                errors.append(f"{context}: vessel power demand exceeds connector {connector_id} rating")
            if connector_in_outage(connector, start, end):
                errors.append(f"{context}: connector {connector_id} is in outage during service")

        assignment = {
            "vessel_id": vessel_id,
            "vessel": vessel,
            "berth_id": berth_id,
            "berth": berth,
            "start": start,
            "end": end,
            "duration": duration,
            "crane_count": crane_count,
            "handling": option,
            "power_mode": power_mode,
            "ops_connector": connector_id,
        }
        assignments[vessel_id] = assignment
        for key, value in selected_cost(assignment, data).items():
            objective_terms[key] += value

    assignment_list = list(assignments.values())

    for idx, left in enumerate(assignment_list):
        for right in assignment_list[idx + 1 :]:
            if left["berth_id"] == right["berth_id"] and overlaps(
                interval(left["start"], left["duration"]),
                interval(right["start"], right["duration"]),
            ):
                errors.append(f"Berth overlap on {left['berth_id']}: {left['vessel_id']} and {right['vessel_id']}")

    for cap in data["crane_caps"]:
        pool_id = cap["pool_id"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            load = 0
            for assignment in assignment_list:
                if not active_in_hour(assignment, hour):
                    continue
                if pool_id == "GLOBAL" or assignment["berth"]["crane_pool"] == pool_id:
                    load += assignment["crane_count"]
            if load > i(cap, "max_cranes"):
                errors.append(f"Crane pool {pool_id} exceeds capacity at hour {hour}: {load} > {i(cap, 'max_cranes')}")

    for connector_id in connectors:
        for hour in range(horizon):
            users = [
                assignment["vessel_id"]
                for assignment in assignment_list
                if assignment["power_mode"] == "shore_power"
                and assignment["ops_connector"] == connector_id
                and active_in_hour(assignment, hour)
            ]
            if len(users) > 1:
                errors.append(f"Connector {connector_id} has simultaneous users at hour {hour}: {', '.join(users)}")
        connector_assignments = [
            assignment
            for assignment in assignment_list
            if assignment["power_mode"] == "shore_power" and assignment["ops_connector"] == connector_id
        ]
        for idx, left in enumerate(connector_assignments):
            for right in connector_assignments[idx + 1 :]:
                if connector_buffer_conflict(left, right, connectors[connector_id]):
                    errors.append(
                        f"Connector {connector_id} switch buffer violated by {left['vessel_id']} and {right['vessel_id']}"
                    )

    for rule in data["crane_reposition_buffers"]:
        min_cranes = i(rule, "min_crane_count")
        buffer = i(rule, "min_reposition_hours")
        for left in assignment_list:
            if left["berth_id"] != rule["from_berth"] or left["crane_count"] < min_cranes:
                continue
            for right in assignment_list:
                if right["berth_id"] != rule["to_berth"] or right["crane_count"] < min_cranes:
                    continue
                if left["vessel_id"] == right["vessel_id"]:
                    continue
                if left["end"] <= right["start"] and right["start"] - left["end"] < buffer:
                    errors.append(
                        f"Crane reposition rule {rule['rule_id']} violated from {left['vessel_id']} to {right['vessel_id']}"
                    )

    for rule in data["adjacent_crane_interference"]:
        berths_in_rule = {rule["berth_id_a"], rule["berth_id_b"]}
        for hour in range(horizon):
            active = [
                assignment
                for assignment in assignment_list
                if assignment["berth_id"] in berths_in_rule and active_in_hour(assignment, hour)
            ]
            if len(active) < 2:
                continue
            load = sum(stage_crane_interference(assignment, hour, data) for assignment in active)
            if load > f(rule, "max_combined_interference_units") + EPS:
                users = ", ".join(assignment["vessel_id"] for assignment in active)
                errors.append(
                    f"Adjacent crane interference {rule['rule_id']} exceeds limit at hour {hour}: {load:.3f} by {users}"
                )

    for cap in data["yard_caps"]:
        block = cap["yard_block"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            reefer_load = 0.0
            move_rate = 0.0
            for assignment in assignment_list:
                if assignment["berth"]["yard_block"] != block or not active_in_hour(assignment, hour):
                    continue
                reefer_load += stage_reefer_load(assignment, hour, data)
                move_rate += stage_move_rate(assignment, hour, data)
            if reefer_load > f(cap, "max_reefer_plugs") + EPS:
                errors.append(f"Yard block {block} exceeds reefer capacity at hour {hour}: {reefer_load:.3f}")
            if move_rate > f(cap, "max_move_rate") + EPS:
                errors.append(f"Yard block {block} exceeds move-rate capacity at hour {hour}: {move_rate:.3f}")

    covered_starts: set[str] = set()
    covered_departures: set[str] = set()
    for window in data["tug_windows"]:
        start_count = 0
        departure_count = 0
        for assignment in assignment_list:
            if i(window, "hour_start") <= assignment["start"] < i(window, "hour_end"):
                start_count += 1
                covered_starts.add(assignment["vessel_id"])
            if i(window, "hour_start") <= assignment["end"] < i(window, "hour_end"):
                departure_count += 1
                covered_departures.add(assignment["vessel_id"])
        if start_count > i(window, "max_starts"):
            errors.append(f"Tug window {window['window_id']} exceeds start limit: {start_count} > {i(window, 'max_starts')}")
        if departure_count > i(window, "max_departures"):
            errors.append(
                f"Tug window {window['window_id']} exceeds departure limit: {departure_count} > {i(window, 'max_departures')}"
            )
    for vessel_id in sorted(set(assignments) - covered_starts):
        errors.append(f"{vessel_id}: start hour is not covered by any tug window")
    for vessel_id in sorted(set(assignments) - covered_departures):
        errors.append(f"{vessel_id}: departure hour is not covered by any tug window")

    for rule in data["separation"]:
        left = assignments.get(rule["vessel_id_a"])
        right = assignments.get(rule["vessel_id_b"])
        if not left or not right:
            continue
        if not overlaps(interval(left["start"], left["duration"]), interval(right["start"], right["duration"])):
            continue
        gap = abs(i(left["berth"], "position_index") - i(right["berth"], "position_index"))
        if gap < i(rule, "min_berth_gap"):
            errors.append(
                f"Separation rule {rule['rule_id']} violated by {left['vessel_id']} and {right['vessel_id']}: gap {gap}"
            )

    by_service: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for assignment in assignment_list:
        by_service[assignment["vessel"]["service"]].append(assignment)
    for commitment in data["service_commitments"]:
        service_assignments = by_service.get(commitment["service"], [])
        shore_count = sum(1 for assignment in service_assignments if assignment["power_mode"] == "shore_power")
        delay_hours = sum(max(0, assignment["end"] - i(assignment["vessel"], "due_hour")) for assignment in service_assignments)
        if shore_count < i(commitment, "min_shore_power_vessels"):
            errors.append(
                f"Service {commitment['service']} uses too few shore-power calls: {shore_count} < {i(commitment, 'min_shore_power_vessels')}"
            )
        if delay_hours > f(commitment, "max_total_delay_hours") + EPS:
            errors.append(
                f"Service {commitment['service']} exceeds total delay hours: {delay_hours:.3f} > {f(commitment, 'max_total_delay_hours')}"
            )

    total = sum(objective_terms.values())
    return {
        "feasible": not errors,
        "errors": errors,
        "error_count": len(errors),
        "objective": total if not errors else None,
        "score": total if not errors else None,
        "objective_terms": dict(sorted(objective_terms.items())),
        "assignments_checked": len(assignments),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    result = validate_and_score(args.solution, args.env_dir)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

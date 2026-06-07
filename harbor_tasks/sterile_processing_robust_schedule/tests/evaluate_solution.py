#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "sterile_processing_robust_schedule"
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
    "case_id",
    "room_id",
    "start_min",
    "scheduled",
    "tray_type",
    "quantity",
    "source",
    "source_case_id",
    "batch_id",
    "washer_id",
    "wash_start",
    "assembly_station",
    "assembly_start",
    "sterilizer_id",
    "sterilizer_start",
    "loaner_vendor",
    "emergency_flag",
    "notes",
]
EPS = 1e-7


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def f(row: dict[str, Any], key: str) -> float:
    return float(row[key])


def i(row: dict[str, Any], key: str) -> int:
    return int(round(float(row[key])))


def flag(row: dict[str, Any], key: str) -> bool:
    return i(row, key) == 1


def coerce_row(row: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        text = "" if value is None else value.strip()
        if text == "":
            result[key] = ""
            continue
        try:
            if "." not in text and "e" not in text.lower():
                result[key] = int(text)
            else:
                result[key] = float(text)
        except ValueError:
            result[key] = text
    return result


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    cases = {row["case_id"]: coerce_row(row) for row in read_csv(data_dir / "cases.csv")}
    rooms = {row["room_id"]: coerce_row(row) for row in read_csv(data_dir / "rooms.csv")}
    trays = {row["tray_type"]: coerce_row(row) for row in read_csv(data_dir / "tray_types.csv")}
    washers = {row["washer_id"]: coerce_row(row) for row in read_csv(data_dir / "washers.csv")}
    sterilizers = {row["sterilizer_id"]: coerce_row(row) for row in read_csv(data_dir / "sterilizers.csv")}
    stations = {row["station_id"]: coerce_row(row) for row in read_csv(data_dir / "assembly_stations.csv")}
    scenarios = {row["scenario_id"]: coerce_row(row) for row in read_csv(data_dir / "scenarios.csv")}
    routes = {row["route_id"]: coerce_row(row) for row in read_csv(data_dir / "cart_delivery_routes.csv")}
    cart_windows = [coerce_row(row) for row in read_csv(data_dir / "cart_delivery_windows.csv")]
    rules = {row["specialty"]: coerce_row(row) for row in read_csv(data_dir / "specialty_rules.csv")}
    requirements: dict[tuple[str, str], int] = {}
    for row in read_csv(data_dir / "case_tray_requirements.csv"):
        key = (row["case_id"], row["tray_type"])
        requirements[key] = requirements.get(key, 0) + int(float(row["quantity"]))
    vendors: dict[tuple[str, str], dict[str, Any]] = {}
    for row in read_csv(data_dir / "loaner_vendors.csv"):
        coerced = coerce_row(row)
        vendors[(str(coerced["vendor_id"]), str(coerced["tray_type"]))] = coerced
    return {
        "config": config,
        "cases": cases,
        "rooms": rooms,
        "trays": trays,
        "washers": washers,
        "sterilizers": sterilizers,
        "stations": stations,
        "scenarios": scenarios,
        "routes": routes,
        "cart_windows": cart_windows,
        "rules": rules,
        "requirements": requirements,
        "vendors": vendors,
    }


def parse_int_text(text: str, line_no: int, field: str, errors: list[str], minimum: int | None = None) -> int | None:
    try:
        value_float = float(text)
        value = int(round(value_float))
    except Exception:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    if abs(value_float - value) > EPS:
        errors.append(f"Line {line_no}: {field} must be an integer")
        return None
    if minimum is not None and value < minimum:
        errors.append(f"Line {line_no}: {field} must be at least {minimum}")
        return None
    return value


def parse_blank(row: dict[str, str], fields: list[str], line_no: int, errors: list[str]) -> None:
    for field in fields:
        if (row.get(field) or "").strip():
            errors.append(f"Line {line_no}: {field} must be blank for this row type")


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    case_rows: dict[str, dict[str, Any]] = {}
    tray_rows: list[dict[str, Any]] = []
    batch_rows: list[dict[str, Any]] = []
    cart_rows: list[dict[str, Any]] = []
    seen_batches: set[tuple[str, str]] = set()
    seen_carts: set[tuple[str, str]] = set()
    try:
        handle = path.open(newline="", encoding="utf-8")
    except OSError as exc:
        return {}, [f"Could not open solution: {exc}"]
    with handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            if row_type == "case":
                parse_blank(
                    row,
                    [
                        "scenario_id",
                        "tray_type",
                        "quantity",
                        "source",
                        "source_case_id",
                        "batch_id",
                        "washer_id",
                        "wash_start",
                        "assembly_station",
                        "assembly_start",
                        "sterilizer_id",
                        "sterilizer_start",
                        "loaner_vendor",
                        "emergency_flag",
                    ],
                    line_no,
                    errors,
                )
                case_id = (row.get("case_id") or "").strip()
                if case_id not in data["cases"]:
                    errors.append(f"Line {line_no}: unknown case_id {case_id}")
                    continue
                if case_id in case_rows:
                    errors.append(f"Line {line_no}: duplicate case row for {case_id}")
                    continue
                scheduled = parse_int_text((row.get("scheduled") or "").strip(), line_no, "scheduled", errors, 0)
                if scheduled not in {0, 1}:
                    errors.append(f"Line {line_no}: scheduled must be 0 or 1")
                    continue
                room_id = (row.get("room_id") or "").strip()
                start_text = (row.get("start_min") or "").strip()
                if scheduled == 1:
                    if room_id not in data["rooms"]:
                        errors.append(f"Line {line_no}: unknown room_id {room_id}")
                        continue
                    start = parse_int_text(start_text, line_no, "start_min", errors, 0)
                    if start is None:
                        continue
                else:
                    if room_id or start_text:
                        errors.append(f"Line {line_no}: unscheduled case rows must leave room_id and start_min blank")
                    start = None
                case_rows[case_id] = {
                    "case_id": case_id,
                    "scheduled": scheduled,
                    "room_id": room_id,
                    "start_min": start,
                    "line_no": line_no,
                }
            elif row_type == "tray":
                parse_blank(
                    row,
                    [
                        "room_id",
                        "start_min",
                        "scheduled",
                        "source_case_id",
                        "batch_id",
                        "washer_id",
                        "wash_start",
                        "assembly_station",
                        "assembly_start",
                        "sterilizer_id",
                        "sterilizer_start",
                    ],
                    line_no,
                    errors,
                )
                scenario_id = (row.get("scenario_id") or "").strip()
                case_id = (row.get("case_id") or "").strip()
                tray_type = (row.get("tray_type") or "").strip()
                source = (row.get("source") or "").strip().lower()
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if case_id not in data["cases"]:
                    errors.append(f"Line {line_no}: unknown case_id {case_id}")
                    continue
                if tray_type not in data["trays"]:
                    errors.append(f"Line {line_no}: unknown tray_type {tray_type}")
                    continue
                if source not in {"initial", "reprocessed", "loaner", "emergency"}:
                    errors.append(f"Line {line_no}: source must be initial, reprocessed, loaner, or emergency")
                    continue
                quantity = parse_int_text((row.get("quantity") or "").strip(), line_no, "quantity", errors, 1)
                if quantity is None:
                    continue
                emergency_flag = 0
                if (row.get("emergency_flag") or "").strip():
                    parsed_flag = parse_int_text((row.get("emergency_flag") or "").strip(), line_no, "emergency_flag", errors, 0)
                    if parsed_flag not in {0, 1}:
                        errors.append(f"Line {line_no}: emergency_flag must be 0 or 1")
                        continue
                    emergency_flag = parsed_flag
                loaner_vendor = (row.get("loaner_vendor") or "").strip()
                if source == "loaner" and not loaner_vendor:
                    errors.append(f"Line {line_no}: loaner tray rows must name loaner_vendor")
                if source != "loaner" and loaner_vendor:
                    errors.append(f"Line {line_no}: non-loaner tray rows must leave loaner_vendor blank")
                tray_rows.append(
                    {
                        "scenario_id": scenario_id,
                        "case_id": case_id,
                        "tray_type": tray_type,
                        "quantity": quantity,
                        "source": source,
                        "loaner_vendor": loaner_vendor,
                        "emergency_flag": emergency_flag,
                        "line_no": line_no,
                    }
                )
            elif row_type == "batch":
                parse_blank(row, ["room_id", "start_min", "scheduled", "loaner_vendor"], line_no, errors)
                scenario_id = (row.get("scenario_id") or "").strip()
                batch_id = (row.get("batch_id") or "").strip()
                tray_type = (row.get("tray_type") or "").strip()
                source_case_id = (row.get("source_case_id") or "").strip()
                washer_id = (row.get("washer_id") or "").strip()
                station_id = (row.get("assembly_station") or "").strip()
                sterilizer_id = (row.get("sterilizer_id") or "").strip()
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if not batch_id:
                    errors.append(f"Line {line_no}: batch_id is required")
                    continue
                if (scenario_id, batch_id) in seen_batches:
                    errors.append(f"Line {line_no}: duplicate batch_id {batch_id} in {scenario_id}")
                    continue
                seen_batches.add((scenario_id, batch_id))
                if tray_type not in data["trays"]:
                    errors.append(f"Line {line_no}: unknown tray_type {tray_type}")
                    continue
                if source_case_id != "INIT" and source_case_id not in data["cases"]:
                    errors.append(f"Line {line_no}: source_case_id must be INIT or a known case")
                    continue
                if washer_id not in data["washers"]:
                    errors.append(f"Line {line_no}: unknown washer_id {washer_id}")
                    continue
                if station_id not in data["stations"]:
                    errors.append(f"Line {line_no}: unknown assembly_station {station_id}")
                    continue
                if sterilizer_id not in data["sterilizers"]:
                    errors.append(f"Line {line_no}: unknown sterilizer_id {sterilizer_id}")
                    continue
                quantity = parse_int_text((row.get("quantity") or "").strip(), line_no, "quantity", errors, 1)
                wash_start = parse_int_text((row.get("wash_start") or "").strip(), line_no, "wash_start", errors, 0)
                assembly_start = parse_int_text((row.get("assembly_start") or "").strip(), line_no, "assembly_start", errors, 0)
                sterilizer_start = parse_int_text((row.get("sterilizer_start") or "").strip(), line_no, "sterilizer_start", errors, 0)
                if None in {quantity, wash_start, assembly_start, sterilizer_start}:
                    continue
                emergency_flag = 0
                if (row.get("emergency_flag") or "").strip():
                    parsed_flag = parse_int_text((row.get("emergency_flag") or "").strip(), line_no, "emergency_flag", errors, 0)
                    if parsed_flag not in {0, 1}:
                        errors.append(f"Line {line_no}: emergency_flag must be 0 or 1")
                        continue
                    emergency_flag = parsed_flag
                batch_rows.append(
                    {
                        "scenario_id": scenario_id,
                        "batch_id": batch_id,
                        "tray_type": tray_type,
                        "quantity": quantity,
                        "source": (row.get("source") or "").strip().lower(),
                        "source_case_id": source_case_id,
                        "washer_id": washer_id,
                        "wash_start": wash_start,
                        "assembly_station": station_id,
                        "assembly_start": assembly_start,
                        "sterilizer_id": sterilizer_id,
                        "sterilizer_start": sterilizer_start,
                        "emergency_flag": emergency_flag,
                        "line_no": line_no,
                    }
                )
            elif row_type == "cart":
                parse_blank(
                    row,
                    [
                        "scheduled",
                        "tray_type",
                        "source_case_id",
                        "washer_id",
                        "wash_start",
                        "assembly_station",
                        "assembly_start",
                        "sterilizer_id",
                        "sterilizer_start",
                        "loaner_vendor",
                        "emergency_flag",
                    ],
                    line_no,
                    errors,
                )
                scenario_id = (row.get("scenario_id") or "").strip()
                case_id = (row.get("case_id") or "").strip()
                room_id = (row.get("room_id") or "").strip()
                route_id = (row.get("source") or "").strip()
                cart_id = (row.get("batch_id") or "").strip()
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if case_id not in data["cases"]:
                    errors.append(f"Line {line_no}: unknown case_id {case_id}")
                    continue
                if room_id not in data["rooms"]:
                    errors.append(f"Line {line_no}: unknown room_id {room_id}")
                    continue
                if route_id not in data["routes"]:
                    errors.append(f"Line {line_no}: unknown cart route {route_id}")
                    continue
                if not cart_id:
                    errors.append(f"Line {line_no}: cart rows must provide batch_id as cart id")
                    continue
                if (scenario_id, case_id) in seen_carts:
                    errors.append(f"Line {line_no}: duplicate cart row for {scenario_id}/{case_id}")
                    continue
                seen_carts.add((scenario_id, case_id))
                depart = parse_int_text((row.get("start_min") or "").strip(), line_no, "start_min", errors, 0)
                quantity = parse_int_text((row.get("quantity") or "").strip(), line_no, "quantity", errors, 1)
                if depart is None or quantity is None:
                    continue
                cart_rows.append(
                    {
                        "scenario_id": scenario_id,
                        "case_id": case_id,
                        "room_id": room_id,
                        "route_id": route_id,
                        "cart_id": cart_id,
                        "depart_min": depart,
                        "quantity": quantity,
                        "line_no": line_no,
                    }
                )
            else:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")

    missing_cases = sorted(set(data["cases"]) - set(case_rows))
    if missing_cases:
        errors.append(f"Missing case rows: {missing_cases[:8]}")
    return {"cases": case_rows, "trays": tray_rows, "batches": batch_rows, "carts": cart_rows}, errors


def allowed_room(data: dict[str, Any], case: dict[str, Any], room: dict[str, Any]) -> tuple[bool, str]:
    rule = data["rules"][case["specialty"]]
    allowed = {part.strip() for part in str(rule["allowed_service_lines"]).split(",")}
    if room["service_line"] not in allowed:
        return False, "room service line is not allowed"
    if flag(case, "robot_required") and not flag(room, "robot_ready"):
        return False, "robotic case needs robot-ready room"
    if flag(case, "implant_case") and not flag(room, "implant_storage"):
        return False, "implant case needs implant storage room"
    return True, "ok"


def batch_timing(data: dict[str, Any], scenario_id: str, batch: dict[str, Any]) -> dict[str, float]:
    scenario = data["scenarios"][scenario_id]
    tray = data["trays"][batch["tray_type"]]
    washer = data["washers"][batch["washer_id"]]
    station = data["stations"][batch["assembly_station"]]
    sterilizer = data["sterilizers"][batch["sterilizer_id"]]
    quantity = batch["quantity"]
    wash_duration = math.ceil(f(washer, "cycle_minutes") * f(scenario, "wash_multiplier"))
    assembly_duration = math.ceil(
        f(tray, "assembly_minutes") * quantity * f(scenario, "assembly_multiplier") / max(1.0, f(station, "parallel_techs"))
    )
    sterilizer_duration = math.ceil(f(sterilizer, "cycle_minutes") * f(scenario, "sterilizer_multiplier"))
    ready = batch["sterilizer_start"] + sterilizer_duration + f(tray, "dry_minutes") + f(tray, "inspection_minutes")
    if flag(tray, "implant_sensitive"):
        ready += f(sterilizer, "implant_quarantine_min")
    return {
        "wash_end": batch["wash_start"] + wash_duration,
        "assembly_end": batch["assembly_start"] + assembly_duration,
        "sterilizer_end": batch["sterilizer_start"] + sterilizer_duration,
        "ready_min": ready,
        "assembly_duration": assembly_duration,
        "wash_duration": wash_duration,
        "sterilizer_duration": sterilizer_duration,
    }


def intervals_overlap(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return max(a[0], b[0]) < min(a[1], b[1]) - EPS


def validate_and_score(solution: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    config = data["config"]
    case_plan = solution["cases"]

    case_cost = 0.0
    scheduled_cases: dict[str, dict[str, Any]] = {}
    room_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    for case_id, row in sorted(case_plan.items()):
        case = data["cases"][case_id]
        if row["scheduled"] == 0:
            penalty = max(f(case, "cancel_penalty"), f(config, "unserved_case_penalty_floor"))
            if flag(case, "mandatory"):
                penalty *= 4.0
            case_cost += penalty
            continue
        room = data["rooms"][row["room_id"]]
        ok, reason = allowed_room(data, case, room)
        if not ok:
            errors.append(f"Case {case_id}: {reason}")
        start = row["start_min"]
        if start + EPS < f(case, "release_min"):
            errors.append(f"Case {case_id}: starts before release time")
        if start - f(case, "target_start_min") > f(config, "max_open_case_delay_min") + EPS:
            errors.append(f"Case {case_id}: delay exceeds maximum allowed case delay")
        delay = max(0.0, start - f(case, "target_start_min"))
        case_cost += delay * f(case, "delay_penalty_per_min")
        end = start + f(case, "duration_min")
        interval_end = end + max(f(case, "turnover_min"), f(room, "turnover_buffer_min"))
        room_intervals[row["room_id"]].append((start, interval_end, case_id))
        scheduled_cases[case_id] = {
            "start": start,
            "end": end,
            "room_id": row["room_id"],
            "case": case,
        }

    for room_id, intervals in room_intervals.items():
        intervals.sort()
        room = data["rooms"][room_id]
        for start, end, case_id in intervals:
            if start + EPS < f(room, "open_min"):
                errors.append(f"Case {case_id}: room {room_id} is not open yet")
            overtime = max(0.0, end - f(room, "close_min"))
            if overtime > f(config, "max_room_overtime_min") + EPS:
                errors.append(f"Room {room_id}: overtime exceeds maximum for case {case_id}")
            case_cost += overtime * f(config, "room_overtime_weight")
        for left, right in zip(intervals, intervals[1:]):
            if intervals_overlap((left[0], left[1]), (right[0], right[1])):
                errors.append(f"Room {room_id}: cases {left[2]} and {right[2]} overlap")

    tray_rows_by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in solution["trays"]:
        tray_rows_by_scenario[row["scenario_id"]].append(row)
    batch_rows_by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in solution["batches"]:
        batch_rows_by_scenario[row["scenario_id"]].append(row)
    cart_rows_by_scenario: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in solution["carts"]:
        cart_rows_by_scenario[row["scenario_id"]].append(row)

    scenario_costs: dict[str, float] = {}
    scenario_diagnostics: dict[str, Any] = {}
    for scenario_id, scenario in data["scenarios"].items():
        scenario_errors, scenario_cost, diagnostics = evaluate_scenario(
            scenario_id,
            data,
            scheduled_cases,
            tray_rows_by_scenario.get(scenario_id, []),
            batch_rows_by_scenario.get(scenario_id, []),
            cart_rows_by_scenario.get(scenario_id, []),
        )
        errors.extend(scenario_errors)
        scenario_costs[scenario_id] = scenario_cost
        scenario_diagnostics[scenario_id] = diagnostics

    expected = sum(f(data["scenarios"][sid], "probability") * cost for sid, cost in scenario_costs.items())
    tail = max(scenario_costs.values()) if scenario_costs else 0.0
    objective = case_cost + expected + f(config, "scenario_tail_weight") * tail
    return {
        "feasible": not errors,
        "errors": errors[:80],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "case_schedule_cost": case_cost,
        "expected_scenario_cost": expected,
        "tail_scenario_cost": tail,
        "scenario_costs": scenario_costs,
        "diagnostics": scenario_diagnostics,
    }


def evaluate_scenario(
    scenario_id: str,
    data: dict[str, Any],
    scheduled_cases: dict[str, dict[str, Any]],
    tray_rows: list[dict[str, Any]],
    batch_rows: list[dict[str, Any]],
    cart_rows: list[dict[str, Any]],
) -> tuple[list[str], float, dict[str, Any]]:
    errors: list[str] = []
    config = data["config"]
    scenario = data["scenarios"][scenario_id]
    coverage: dict[tuple[str, str], int] = defaultdict(int)
    regular_use: dict[tuple[str, str], int] = defaultdict(int)
    loaner_use: dict[tuple[str, str, str], int] = defaultdict(int)
    emergency_use: dict[tuple[str, str], int] = defaultdict(int)
    emergency_case_count: dict[str, int] = defaultdict(int)
    loaner_cost = 0.0
    checkin_minutes = 0.0
    cart_errors, cart_cost, cart_departures, cart_diag = evaluate_carts(
        scenario_id,
        data,
        scheduled_cases,
        cart_rows,
    )
    errors.extend(cart_errors)

    for row in tray_rows:
        case_id = row["case_id"]
        tray_type = row["tray_type"]
        quantity = row["quantity"]
        if case_id not in scheduled_cases:
            errors.append(f"{scenario_id}: tray row for unscheduled case {case_id}")
            continue
        if (case_id, tray_type) not in data["requirements"]:
            errors.append(f"{scenario_id}: case {case_id} does not require tray {tray_type}")
            continue
        coverage[(case_id, tray_type)] += quantity
        tray = data["trays"][tray_type]
        case = scheduled_cases[case_id]["case"]
        start = scheduled_cases[case_id]["start"]
        cart_depart = cart_departures.get(case_id, start)
        if row["source"] in {"initial", "reprocessed"}:
            regular_use[(case_id, tray_type)] += quantity
        elif row["source"] == "loaner":
            if not flag(tray, "loaner_allowed"):
                errors.append(f"{scenario_id}: tray {tray_type} is not loaner-allowed")
            vendor_key = (row["loaner_vendor"], tray_type)
            vendor = data["vendors"].get(vendor_key)
            if vendor is None:
                errors.append(f"{scenario_id}: unknown vendor/tray pair {row['loaner_vendor']}/{tray_type}")
            else:
                arrival = f(vendor, "arrival_min") + f(scenario, "loaner_delay_min")
                if arrival > cart_depart + EPS:
                    errors.append(f"{scenario_id}: loaner {row['loaner_vendor']}/{tray_type} arrives after cart departure for case {case_id}")
                if flag(tray, "implant_sensitive") and flag(case, "implant_case") and not flag(vendor, "credentialed_implant"):
                    errors.append(f"{scenario_id}: vendor {row['loaner_vendor']} is not implant-credentialed for {tray_type}")
                loaner_use[(row["loaner_vendor"], tray_type, scenario_id)] += quantity
                loaner_cost += quantity * f(vendor, "cost_per_set")
                checkin_minutes += quantity * f(vendor, "checkin_minutes_per_set")
        elif row["source"] == "emergency":
            if not flag(tray, "emergency_allowed"):
                errors.append(f"{scenario_id}: tray {tray_type} is not emergency-sterilization allowed")
            if row["emergency_flag"] != 1:
                errors.append(f"{scenario_id}: emergency tray row for {case_id}/{tray_type} must set emergency_flag")
            emergency_use[(case_id, tray_type)] += quantity
            emergency_case_count[str(case["specialty"])] += 1

    for case_id in scheduled_cases:
        for (req_case_id, tray_type), required in data["requirements"].items():
            if req_case_id != case_id:
                continue
            actual = coverage.get((case_id, tray_type), 0)
            if actual != required:
                errors.append(f"{scenario_id}: case {case_id} tray {tray_type} has quantity {actual}, expected {required}")

    for (vendor_id, tray_type, _sid), quantity in loaner_use.items():
        vendor = data["vendors"][(vendor_id, tray_type)]
        if quantity > i(vendor, "max_sets"):
            errors.append(f"{scenario_id}: vendor {vendor_id}/{tray_type} supplies {quantity}, above max {vendor['max_sets']}")

    total_emergency = sum(emergency_use.values())
    if total_emergency > i(scenario, "max_emergency_cycles"):
        errors.append(f"{scenario_id}: emergency cycles {total_emergency} exceed scenario limit {scenario['max_emergency_cycles']}")
    for specialty, count in emergency_case_count.items():
        max_cases = i(data["rules"][specialty], "max_emergency_cases")
        if count > max_cases:
            errors.append(f"{scenario_id}: emergency cycles for {specialty} exceed specialty limit {max_cases}")

    batch_cost, batch_errors, ready_events, source_consumption, spd_overtime, batch_diag = evaluate_batches(
        scenario_id,
        data,
        scheduled_cases,
        batch_rows,
    )
    errors.extend(batch_errors)

    dirty_available: dict[tuple[str, str], int] = defaultdict(int)
    for tray_type, tray in data["trays"].items():
        dirty_available[("INIT", tray_type)] += i(tray, "initial_dirty_sets")
    for (case_id, tray_type), quantity in regular_use.items():
        dirty_available[(case_id, tray_type)] += quantity
    for (case_id, tray_type), quantity in emergency_use.items():
        dirty_available[(case_id, tray_type)] += quantity
    for key, quantity in source_consumption.items():
        if quantity > dirty_available.get(key, 0):
            errors.append(f"{scenario_id}: batches consume {quantity} dirty {key[1]} sets from {key[0]}, only {dirty_available.get(key, 0)} available")

    events: list[tuple[float, int, str, int, str]] = []
    for tray_type, tray in data["trays"].items():
        initial = math.floor(i(tray, "initial_sterile_sets") * f(scenario, "initial_sterile_multiplier") + EPS)
        events.append((0.0, 0, tray_type, initial, "initial"))
    for ready_min, tray_type, quantity, batch_id in ready_events:
        events.append((ready_min, 0, tray_type, quantity, batch_id))
    for case_id, info in scheduled_cases.items():
        for (req_case_id, tray_type), _required in data["requirements"].items():
            if req_case_id != case_id:
                continue
            quantity = regular_use.get((case_id, tray_type), 0)
            if quantity:
                cart_depart = cart_departures.get(case_id, info["start"])
                events.append((cart_depart, 1, tray_type, -quantity, case_id))
    events.sort()
    inventory = defaultdict(int)
    min_inventory = defaultdict(int)
    for event_time, _order, tray_type, delta, label in events:
        inventory[tray_type] += delta
        min_inventory[tray_type] = min(min_inventory[tray_type], inventory[tray_type])
        if inventory[tray_type] < 0:
            errors.append(f"{scenario_id}: regular inventory for {tray_type} is negative at minute {event_time} after {label}")

    emergency_cost = 0.0
    for (case_id, tray_type), quantity in emergency_use.items():
        tray = data["trays"][tray_type]
        case = scheduled_cases[case_id]["case"]
        emergency_cost += quantity * f(config, "emergency_cycle_penalty")
        if flag(tray, "implant_sensitive") or flag(case, "implant_case"):
            emergency_cost += quantity * f(config, "implant_emergency_penalty")
    checkin_cost = checkin_minutes * f(config, "loaner_checkin_penalty")
    collision_cost = 0.0
    for row in tray_rows:
        tray = data["trays"][row["tray_type"]]
        if not flag(tray, "robot_pack_eligible"):
            collision_cost += row["quantity"] * f(tray, "collision_risk") * f(config, "robot_collision_penalty_weight") * 0.12
        elif row["source"] == "reprocessed":
            collision_cost += row["quantity"] * f(tray, "collision_risk") * f(config, "robot_collision_penalty_weight") * 0.04

    scenario_cost = (
        batch_cost
        + loaner_cost
        + checkin_cost
        + cart_cost
        + emergency_cost
        + collision_cost
        + spd_overtime * f(config, "spd_overtime_weight")
    )
    diagnostics = {
        "tray_rows": len(tray_rows),
        "batch_rows": len(batch_rows),
        "loaner_sets": sum(loaner_use.values()),
        "emergency_sets": total_emergency,
        "cart_diag": cart_diag,
        "spd_overtime": spd_overtime,
        "batch_diag": batch_diag,
    }
    return errors, scenario_cost, diagnostics


def evaluate_carts(
    scenario_id: str,
    data: dict[str, Any],
    scheduled_cases: dict[str, dict[str, Any]],
    cart_rows: list[dict[str, Any]],
) -> tuple[list[str], float, dict[str, float], dict[str, Any]]:
    errors: list[str] = []
    config = data["config"]
    carts_by_case = {row["case_id"]: row for row in cart_rows}
    departures: dict[str, float] = {}
    cost = 0.0
    candidates_by_elevator: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for case_id in sorted(set(scheduled_cases) - set(carts_by_case)):
        errors.append(f"{scenario_id}: missing cart delivery row for scheduled case {case_id}")
    for case_id in sorted(set(carts_by_case) - set(scheduled_cases)):
        errors.append(f"{scenario_id}: cart delivery row for unscheduled case {case_id}")

    for case_id, row in carts_by_case.items():
        if case_id not in scheduled_cases:
            continue
        info = scheduled_cases[case_id]
        case = info["case"]
        route = data["routes"][row["route_id"]]
        if row["room_id"] != info["room_id"]:
            errors.append(f"{scenario_id}: cart {row['cart_id']} room does not match scheduled room for {case_id}")
        if route["room_id"] != info["room_id"]:
            errors.append(f"{scenario_id}: route {row['route_id']} does not serve scheduled room for {case_id}")
        if flag(case, "robot_required") and not flag(route, "robot_cart_approved"):
            errors.append(f"{scenario_id}: robotic case {case_id} uses a cart route without robot-cart approval")
        if flag(case, "implant_case") and not flag(route, "implant_approved"):
            errors.append(f"{scenario_id}: implant case {case_id} uses a cart route without implant approval")
        required_trays = sum(qty for (req_case, _tray), qty in data["requirements"].items() if req_case == case_id)
        if row["quantity"] != required_trays:
            errors.append(f"{scenario_id}: cart {row['cart_id']} quantity {row['quantity']} does not match {required_trays} required tray sets")
        if row["quantity"] > i(route, "max_tray_sets_per_cart"):
            errors.append(f"{scenario_id}: cart {row['cart_id']} exceeds route cart capacity")
        depart = row["depart_min"]
        departures[case_id] = depart
        earliest = max(0.0, info["start"] - f(route, "max_staging_lead_min"))
        latest = info["start"] - f(route, "min_room_setup_buffer_min")
        delivered_ready = depart + f(route, "travel_minutes") + f(route, "cart_load_minutes") + f(route, "room_settle_minutes")
        if depart + EPS < earliest:
            errors.append(f"{scenario_id}: cart {row['cart_id']} departs too early for sterile staging window")
        if depart - latest > EPS:
            errors.append(f"{scenario_id}: cart {row['cart_id']} departs too late for room setup buffer")
        if delivered_ready - info["start"] > EPS:
            errors.append(f"{scenario_id}: cart {row['cart_id']} cannot reach the room before case {case_id} starts")
        matching_windows = [
            window
            for window in data["cart_windows"]
            if window["scenario_id"] == scenario_id
            and window["elevator_id"] == route["elevator_id"]
            and f(window, "window_start_min") - EPS <= depart < f(window, "window_end_min") - EPS
        ]
        if not matching_windows:
            errors.append(f"{scenario_id}: cart {row['cart_id']} has no delivery-capacity window on {route['elevator_id']}")
        candidates_by_elevator[route["elevator_id"]].append(
            {
                "cart_id": row["cart_id"],
                "case_id": case_id,
                "tray_sets": row["quantity"],
                "windows": matching_windows,
            }
        )
        delivered = depart + f(route, "travel_minutes") + f(route, "cart_load_minutes")
        dwell = max(0.0, info["start"] - delivered - f(route, "room_settle_minutes") - f(route, "min_room_setup_buffer_min"))
        cost += row["quantity"] * f(route, "handling_cost_per_tray")
        cost += row["quantity"] * dwell * f(config, "cart_early_dwell_penalty_per_tray_min")

    usage: dict[tuple[str, str], dict[str, float]] = defaultdict(lambda: {"trips": 0.0, "tray_sets": 0.0})
    for elevator_id, carts in candidates_by_elevator.items():
        assigned_usage, allocation_errors = allocate_cart_windows(scenario_id, elevator_id, carts)
        errors.extend(allocation_errors)
        for key, values in assigned_usage.items():
            usage[(elevator_id, key)]["trips"] += values["trips"]
            usage[(elevator_id, key)]["tray_sets"] += values["tray_sets"]

    diagnostics = {
        "cart_rows": len(cart_rows),
        "cart_cost": cost,
        "used_windows": {
            f"{elevator}/{window}": values
            for (elevator, window), values in sorted(usage.items())
        },
    }
    return errors, cost, departures, diagnostics


def allocate_cart_windows(
    scenario_id: str,
    elevator_id: str,
    carts: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, float]], list[str]]:
    errors: list[str] = []
    relevant = [cart for cart in carts if cart["windows"]]
    if len(relevant) < len(carts):
        return {}, errors
    relevant.sort(key=lambda cart: (len(cart["windows"]), -cart["tray_sets"], cart["cart_id"]))
    usage: dict[str, dict[str, float]] = defaultdict(lambda: {"trips": 0.0, "tray_sets": 0.0})
    best_usage: dict[str, dict[str, float]] | None = None

    def search(index: int) -> bool:
        nonlocal best_usage
        if index == len(relevant):
            best_usage = {key: dict(value) for key, value in usage.items()}
            return True
        cart = relevant[index]
        windows = sorted(
            cart["windows"],
            key=lambda window: (
                f(window, "window_end_min") - f(window, "window_start_min"),
                window["window_id"],
            ),
        )
        for window in windows:
            window_id = window["window_id"]
            next_trips = usage[window_id]["trips"] + 1
            next_sets = usage[window_id]["tray_sets"] + cart["tray_sets"]
            if next_trips > f(window, "max_cart_trips") + EPS:
                continue
            if next_sets > f(window, "max_tray_sets") + EPS:
                continue
            usage[window_id]["trips"] = next_trips
            usage[window_id]["tray_sets"] = next_sets
            if search(index + 1):
                return True
            usage[window_id]["trips"] -= 1
            usage[window_id]["tray_sets"] -= cart["tray_sets"]
        return False

    if not search(0):
        for cart in relevant:
            window_ids = [window["window_id"] for window in cart["windows"]]
            errors.append(
                f"{scenario_id}: cart {cart['cart_id']} on elevator {elevator_id} cannot be assigned within overlapping capacity windows {window_ids}"
            )
        return {}, errors
    return best_usage or {}, errors


def evaluate_batches(
    scenario_id: str,
    data: dict[str, Any],
    scheduled_cases: dict[str, dict[str, Any]],
    batch_rows: list[dict[str, Any]],
) -> tuple[float, list[str], list[tuple[float, str, int, str]], dict[tuple[str, str], int], float, dict[str, Any]]:
    errors: list[str] = []
    config = data["config"]
    washer_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    station_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    sterilizer_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    source_consumption: dict[tuple[str, str], int] = defaultdict(int)
    ready_events: list[tuple[float, str, int, str]] = []
    cost = 0.0
    max_spd_end = 0.0
    heavy_by_station: dict[str, int] = defaultdict(int)

    for batch in batch_rows:
        tray = data["trays"][batch["tray_type"]]
        washer = data["washers"][batch["washer_id"]]
        station = data["stations"][batch["assembly_station"]]
        sterilizer = data["sterilizers"][batch["sterilizer_id"]]
        scenario = data["scenarios"][scenario_id]
        quantity = batch["quantity"]
        weight = quantity * f(tray, "weight_kg")
        if weight > f(washer, "capacity_kg") + EPS:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} exceeds washer capacity")
        if f(tray, "weight_kg") > 12.0 and not flag(washer, "supports_heavy"):
            errors.append(f"{scenario_id}: batch {batch['batch_id']} uses heavy tray on unsupported washer")
        if sterilizer["cycle_type"] != tray["cycle_type"]:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} uses wrong sterilizer cycle type")
        if weight > f(sterilizer, "capacity_kg") + EPS:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} exceeds sterilizer capacity")
        required_skill = data["rules"][tray["specialty"]]["assembly_skill_group"]
        if station["skill_group"] != required_skill:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} uses assembly station with wrong skill")
        if flag(station, "robot_cell") and not flag(tray, "robot_pack_eligible"):
            errors.append(f"{scenario_id}: batch {batch['batch_id']} sends non-robot tray to robot cell")
        if f(tray, "weight_kg") > 12.0:
            heavy_by_station[batch["assembly_station"]] += quantity

        timing = batch_timing(data, scenario_id, batch)
        if batch["wash_start"] + EPS < f(washer, "open_min"):
            errors.append(f"{scenario_id}: batch {batch['batch_id']} starts before washer opens")
        if timing["wash_end"] - f(washer, "close_min") > f(config, "max_spd_overtime_min") + EPS:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} exceeds washer overtime")
        if batch["assembly_start"] + EPS < timing["wash_end"]:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} assembly starts before wash ends")
        if batch["assembly_start"] + EPS < f(station, "open_min"):
            errors.append(f"{scenario_id}: batch {batch['batch_id']} starts before assembly station opens")
        if timing["assembly_end"] - f(station, "close_min") > f(config, "max_spd_overtime_min") + EPS:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} exceeds assembly overtime")
        if batch["sterilizer_start"] + EPS < timing["assembly_end"]:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} sterilizer starts before assembly ends")
        if batch["sterilizer_start"] + EPS < f(sterilizer, "open_min"):
            errors.append(f"{scenario_id}: batch {batch['batch_id']} starts before sterilizer opens")
        if timing["sterilizer_end"] - f(sterilizer, "close_min") > f(config, "max_spd_overtime_min") + EPS:
            errors.append(f"{scenario_id}: batch {batch['batch_id']} exceeds sterilizer overtime")
        if batch["source_case_id"] != "INIT":
            source_case = scheduled_cases.get(batch["source_case_id"])
            if source_case is None:
                errors.append(f"{scenario_id}: batch {batch['batch_id']} source case is not scheduled")
            elif batch["wash_start"] + EPS < source_case["end"]:
                errors.append(f"{scenario_id}: batch {batch['batch_id']} starts washing before source case ends")
        source_consumption[(batch["source_case_id"], batch["tray_type"])] += quantity
        washer_intervals[batch["washer_id"]].append((batch["wash_start"], timing["wash_end"], batch["batch_id"]))
        station_intervals[batch["assembly_station"]].append((batch["assembly_start"], timing["assembly_end"], batch["batch_id"]))
        sterilizer_intervals[batch["sterilizer_id"]].append((batch["sterilizer_start"], timing["sterilizer_end"], batch["batch_id"]))
        ready_events.append((timing["ready_min"], batch["tray_type"], quantity, batch["batch_id"]))
        max_spd_end = max(max_spd_end, timing["ready_min"])
        cost += quantity * (f(tray, "wash_minutes") * 1.2 + f(tray, "assembly_minutes") * 1.9 + f(sterilizer, "cycle_minutes") * 0.4)
        if flag(sterilizer, "wet_pack_sensitive"):
            cost += quantity * f(data["scenarios"][scenario_id], "wet_pack_risk_multiplier") * 27.0

    for station_id, quantity in heavy_by_station.items():
        limit = i(data["stations"][station_id], "heavy_tray_daily_limit")
        if quantity > limit:
            errors.append(f"{scenario_id}: station {station_id} handles {quantity} heavy trays, above limit {limit}")

    for label, intervals_by_resource in [
        ("washer", washer_intervals),
        ("assembly station", station_intervals),
        ("sterilizer", sterilizer_intervals),
    ]:
        for resource_id, intervals in intervals_by_resource.items():
            intervals.sort()
            for left, right in zip(intervals, intervals[1:]):
                if intervals_overlap((left[0], left[1]), (right[0], right[1])):
                    errors.append(f"{scenario_id}: {label} {resource_id} batches {left[2]} and {right[2]} overlap")

    spd_overtime = max(0.0, max_spd_end - f(data["config"], "nominal_end_min"))
    return cost, errors, ready_events, source_consumption, spd_overtime, {"max_spd_end": max_spd_end}


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    solution, parse_errors = parse_solution(solution_path, data)
    if parse_errors:
        return {
            "feasible": False,
            "errors": parse_errors[:80],
            "error_count": len(parse_errors),
            "objective": None,
            "total_cost": None,
        }
    return validate_and_score(solution, data)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--summary-only", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = evaluate(args.solution, args.env_dir)
    if args.summary_only:
        result = {
            key: result.get(key)
            for key in [
                "feasible",
                "error_count",
                "objective",
                "total_cost",
                "case_schedule_cost",
                "expected_scenario_cost",
                "tail_scenario_cost",
            ]
            if key in result
        }
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "electric_bus_depot_charging"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-5


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    buses = {row["bus_id"]: row for row in read_csv(data_dir / "buses.csv")}
    chargers = {row["charger_id"]: row for row in read_csv(data_dir / "chargers.csv")}
    blocks = {row["block_id"]: row for row in read_csv(data_dir / "service_blocks.csv")}
    compatibility = read_csv(data_dir / "plug_compatibility.csv")
    return {
        "config": config,
        "buses": buses,
        "chargers": chargers,
        "blocks": blocks,
        "compatibility": {(row["plug_family"], row["plug_type"]) for row in compatibility},
        "charging_curve": read_csv(data_dir / "charging_curve.csv"),
        "feeder_capacity": read_csv(data_dir / "feeder_capacity.csv"),
        "site_limits": read_csv(data_dir / "site_import_limits.csv"),
        "aisle_capacity": read_csv(data_dir / "aisle_capacity.csv"),
        "crew_capacity": read_csv(data_dir / "crew_capacity.csv"),
        "prices": read_csv(data_dir / "price_profile.csv"),
    }


def active_interval_contains(row: dict[str, str], hour: int) -> bool:
    return i(row, "hour_start") <= hour < i(row, "hour_end")


def in_outage(charger: dict[str, str], hour: int) -> bool:
    start = i(charger, "outage_start_hour")
    end = i(charger, "outage_end_hour")
    return start >= 0 and start <= hour < end


def price_for_hour(data: dict[str, Any], hour: int) -> float:
    for row in data["prices"]:
        if active_interval_contains(row, hour):
            return f(row, "energy_price_per_kwh")
    raise ValueError(f"No electricity price row covers hour {hour}")


def curve_fraction_for_energy(data: dict[str, Any], bus: dict[str, str], energy: float) -> float:
    soc = energy / f(bus, "battery_kwh")
    if soc < f(data["charging_curve"][0], "soc_min_fraction") - EPS:
        return f(data["charging_curve"][0], "max_power_fraction")
    if soc > f(data["charging_curve"][-1], "soc_max_fraction") + EPS:
        return f(data["charging_curve"][-1], "max_power_fraction")
    for row in data["charging_curve"]:
        lower = f(row, "soc_min_fraction")
        upper = f(row, "soc_max_fraction")
        if soc >= lower - EPS and (soc < upper - EPS or abs(upper - 1.0) <= EPS and soc <= upper + EPS):
            return f(row, "max_power_fraction")
    raise ValueError(f"No charging-curve band covers SOC {soc:.6f}")


def block_eligible(bus: dict[str, str], block: dict[str, str]) -> bool:
    return block["route_group"] in {item.strip() for item in bus["route_groups"].split("|")}


def assigned_blocks_by_bus(assignments: dict[str, str], data: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    by_bus: dict[str, list[dict[str, str]]] = defaultdict(list)
    for block_id, bus_id in assignments.items():
        by_bus[bus_id].append(data["blocks"][block_id])
    for rows in by_bus.values():
        rows.sort(key=lambda row: i(row, "depart_hour"))
    return by_bus


def unavailable_hours_for_blocks(bus: dict[str, str], blocks: list[dict[str, str]], horizon: int) -> set[int]:
    blocked: set[int] = set()
    prep = i(bus, "prep_buffer_hours")
    for block in blocks:
        depart = i(block, "depart_hour")
        ret = i(block, "return_hour")
        for hour in range(max(0, depart - prep), depart):
            blocked.add(hour)
        for hour in range(depart, min(horizon, ret)):
            blocked.add(hour)
    return blocked


def parse_solution(solution_path: Path) -> tuple[dict[str, str], list[dict[str, Any]], list[str]]:
    required = ["row_type", "bus_id", "block_id", "hour", "charger_id", "power_kw"]
    assignments: dict[str, str] = {}
    charge_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != required:
            return assignments, charge_rows, [f"Solution columns must be exactly {required}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in required):
                continue
            row_type = (row.get("row_type") or "").strip().lower()
            bus_id = (row.get("bus_id") or "").strip()
            block_id = (row.get("block_id") or "").strip()
            hour_text = (row.get("hour") or "").strip()
            charger_id = (row.get("charger_id") or "").strip()
            power_text = (row.get("power_kw") or "").strip()
            if row_type == "assignment":
                if not bus_id or not block_id:
                    errors.append(f"Line {line_no}: assignment rows need bus_id and block_id")
                    continue
                if hour_text or charger_id or power_text:
                    errors.append(f"Line {line_no}: assignment rows must leave hour, charger_id, and power_kw blank")
                if block_id in assignments:
                    errors.append(f"Line {line_no}: duplicate assignment for block {block_id}")
                    continue
                assignments[block_id] = bus_id
            elif row_type == "charge":
                if block_id:
                    errors.append(f"Line {line_no}: charge rows must leave block_id blank")
                try:
                    hour = int(float(hour_text))
                except Exception:
                    errors.append(f"Line {line_no}: charge rows need an integer hour")
                    continue
                try:
                    power = float(power_text)
                except Exception:
                    errors.append(f"Line {line_no}: charge rows need numeric power_kw")
                    continue
                charge_rows.append(
                    {
                        "bus_id": bus_id,
                        "hour": hour,
                        "charger_id": charger_id,
                        "power_kw": power,
                        "_line_no": line_no,
                    }
                )
            else:
                errors.append(f"Line {line_no}: row_type must be assignment or charge")
    return assignments, charge_rows, errors


def validate_assignments(assignments: dict[str, str], data: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    buses = data["buses"]
    blocks = data["blocks"]
    unknown_blocks = sorted(set(assignments) - set(blocks))
    missing_blocks = sorted(set(blocks) - set(assignments))
    for block_id in unknown_blocks:
        errors.append(f"Unknown assigned block_id {block_id}")
    for block_id in missing_blocks:
        errors.append(f"Missing assignment for block {block_id}")
    for block_id, bus_id in assignments.items():
        if block_id not in blocks:
            continue
        if bus_id not in buses:
            errors.append(f"Block {block_id} is assigned to unknown bus {bus_id}")
            continue
        if not block_eligible(buses[bus_id], blocks[block_id]):
            errors.append(f"Bus {bus_id} is not qualified for block {block_id} route group {blocks[block_id]['route_group']}")

    by_bus = assigned_blocks_by_bus({k: v for k, v in assignments.items() if k in blocks and v in buses}, data)
    for bus_id, rows in by_bus.items():
        bus = buses[bus_id]
        prep = i(bus, "prep_buffer_hours")
        for left_idx, left in enumerate(rows):
            left_start = max(0, i(left, "depart_hour") - prep)
            left_end = i(left, "return_hour")
            for right in rows[left_idx + 1 :]:
                right_start = max(0, i(right, "depart_hour") - prep)
                right_end = i(right, "return_hour")
                if min(left_end, right_end) > max(left_start, right_start):
                    errors.append(f"Bus {bus_id} has overlapping duty/prep windows for {left['block_id']} and {right['block_id']}")
    return errors


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    horizon = int(config["planning_horizon_hours"])
    efficiency = float(config["charging_efficiency"])
    buses = data["buses"]
    chargers = data["chargers"]
    assignments, rows, errors = parse_solution(solution_path)
    errors.extend(validate_assignments(assignments, data))
    by_bus_blocks = assigned_blocks_by_bus(
        {k: v for k, v in assignments.items() if k in data["blocks"] and v in buses},
        data,
    )

    bus_hour: dict[tuple[str, int], dict[str, Any]] = {}
    charger_hour: dict[tuple[str, int], str] = {}
    power_by_bus_hour: dict[tuple[str, int], float] = defaultdict(float)
    power_by_feeder_hour: dict[tuple[str, int], float] = defaultdict(float)
    active_by_aisle_hour: dict[tuple[str, int], int] = defaultdict(int)
    site_power_by_hour: dict[int, float] = defaultdict(float)
    energy_cost = 0.0
    wear_cost = 0.0

    unavailable = {
        bus_id: unavailable_hours_for_blocks(bus, by_bus_blocks.get(bus_id, []), horizon)
        for bus_id, bus in buses.items()
    }

    for row in rows:
        line_no = row["_line_no"]
        bus_id = row["bus_id"]
        charger_id = row["charger_id"]
        hour = row["hour"]
        power = row["power_kw"]
        if bus_id not in buses:
            errors.append(f"Line {line_no}: unknown bus_id {bus_id}")
            continue
        if charger_id not in chargers:
            errors.append(f"Line {line_no}: unknown charger_id {charger_id}")
            continue
        if hour < 0 or hour >= horizon:
            errors.append(f"Line {line_no}: hour {hour} is outside the planning horizon")
            continue
        if power <= EPS:
            errors.append(f"Line {line_no}: power_kw must be positive for charge rows")
            continue

        bus = buses[bus_id]
        charger = chargers[charger_id]
        if (bus_id, hour) in bus_hour:
            errors.append(f"Line {line_no}: bus {bus_id} is listed more than once in hour {hour}")
            continue
        if (charger_id, hour) in charger_hour:
            errors.append(f"Line {line_no}: charger {charger_id} already serves bus {charger_hour[(charger_id, hour)]} in hour {hour}")
            continue
        if (bus["plug_family"], charger["plug_type"]) not in data["compatibility"]:
            errors.append(f"Line {line_no}: bus {bus_id} is incompatible with charger {charger_id}")
        if in_outage(charger, hour):
            errors.append(f"Line {line_no}: charger {charger_id} is in outage at hour {hour}")
        if hour in unavailable[bus_id]:
            errors.append(f"Line {line_no}: bus {bus_id} is unavailable for charging in hour {hour}")

        max_basic_power = min(f(charger, "max_power_kw"), f(bus, "max_charge_kw"))
        if power < f(charger, "min_power_kw") - EPS or power > max_basic_power + EPS:
            errors.append(f"Line {line_no}: power {power:.6g} violates stable range for bus {bus_id} and charger {charger_id}")

        bus_hour[(bus_id, hour)] = row
        charger_hour[(charger_id, hour)] = bus_id
        power_by_bus_hour[(bus_id, hour)] += power
        power_by_feeder_hour[(charger["feeder_id"], hour)] += power
        active_by_aisle_hour[(charger["aisle_id"], hour)] += 1
        site_power_by_hour[hour] += power
        energy_cost += power * price_for_hour(data, hour)
        wear_cost += efficiency * power * f(bus, "wear_cost_per_kwh")

    for cap in data["feeder_capacity"]:
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            value = power_by_feeder_hour[(cap["feeder_id"], hour)]
            if value > f(cap, "max_kw") + EPS:
                errors.append(f"Feeder {cap['feeder_id']} exceeds capacity in hour {hour}: {value:.4f} kW")

    for cap in data["site_limits"]:
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            value = site_power_by_hour[hour]
            if value > f(cap, "max_site_kw") + EPS:
                errors.append(f"Site import limit {cap['limit_id']} exceeds capacity in hour {hour}: {value:.4f} kW")

    for cap in data["aisle_capacity"]:
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            active = active_by_aisle_hour[(cap["aisle_id"], hour)]
            if active > i(cap, "max_active_buses"):
                errors.append(f"Aisle {cap['aisle_id']} has {active} active buses in hour {hour}")

    session_count_by_bus: dict[str, int] = {}
    session_starts_by_hour: dict[int, int] = defaultdict(int)
    session_ends_by_hour: dict[int, int] = defaultdict(int)
    min_session = int(config["minimum_session_hours"])
    for bus_id, bus in buses.items():
        active = [power_by_bus_hour[(bus_id, hour)] > EPS for hour in range(horizon)]
        sessions: list[tuple[int, int]] = []
        hour = 0
        while hour < horizon:
            if not active[hour]:
                hour += 1
                continue
            start = hour
            while hour < horizon and active[hour]:
                hour += 1
            sessions.append((start, hour))
        session_count_by_bus[bus_id] = len(sessions)
        if len(sessions) > i(bus, "max_sessions"):
            errors.append(f"Bus {bus_id} uses {len(sessions)} sessions, above max_sessions {bus['max_sessions']}")
        for start, end in sessions:
            session_starts_by_hour[start] += 1
            if end < horizon:
                session_ends_by_hour[end] += 1
            if end < horizon and end - start < min_session:
                errors.append(f"Bus {bus_id} has a charging session from {start} to {end} shorter than {min_session} hours")

    for cap in data["crew_capacity"]:
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            starts = session_starts_by_hour[hour]
            finishes = session_ends_by_hour[hour]
            if starts > i(cap, "max_plugin_starts"):
                errors.append(f"Crew plug-in starts exceed capacity in hour {hour}: {starts}")
            if finishes > i(cap, "max_unplug_finishes"):
                errors.append(f"Crew unplug finishes exceed capacity in hour {hour}: {finishes}")

    final_energy: dict[str, float] = {}
    for bus_id, bus in buses.items():
        energy = f(bus, "initial_energy_kwh")
        depart_blocks = {i(block, "depart_hour"): block for block in by_bus_blocks.get(bus_id, [])}
        for hour in range(horizon):
            if hour in depart_blocks:
                block = depart_blocks[hour]
                needed = f(block, "energy_kwh")
                reserve = f(bus, "reserve_kwh")
                if energy < needed + reserve - EPS:
                    errors.append(
                        f"Bus {bus_id} lacks departure energy for {block['block_id']} at hour {hour}: "
                        f"{energy:.4f} kWh available, {needed + reserve:.4f} required"
                    )
                energy -= needed
                if energy < reserve - EPS:
                    errors.append(f"Bus {bus_id} would return below reserve after {block['block_id']}: {energy:.4f} kWh")

            power = power_by_bus_hour[(bus_id, hour)]
            if power > EPS:
                curve_limit = curve_fraction_for_energy(data, bus, energy) * f(bus, "max_charge_kw")
                if power > curve_limit + EPS:
                    errors.append(
                        f"Bus {bus_id} charges {power:.4f} kW in hour {hour}, above SOC curve limit {curve_limit:.4f}"
                    )
            energy += efficiency * power
            if energy > f(bus, "battery_kwh") + EPS:
                errors.append(f"Bus {bus_id} exceeds battery capacity after hour {hour}: {energy:.4f} kWh")
        final_energy[bus_id] = energy
        if energy < f(bus, "target_end_energy_kwh") - EPS:
            errors.append(f"Bus {bus_id} ends with {energy:.4f} kWh, below target {bus['target_end_energy_kwh']}")

    session_starts_total = sum(session_count_by_bus.values())
    peak_site_kw = max(site_power_by_hour.values(), default=0.0)
    demand_cost = peak_site_kw * float(config["site_demand_charge_per_kw"])
    session_cost = session_starts_total * float(config["session_start_cost"])
    objective = energy_cost + wear_cost + demand_cost + session_cost
    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective if feasible else None,
        "score": objective if feasible else None,
        "objective_terms": {
            "energy_cost": energy_cost,
            "wear_cost": wear_cost,
            "demand_cost": demand_cost,
            "session_cost": session_cost,
        },
        "assignments": assignments,
        "peak_site_kw": peak_site_kw,
        "session_count_by_bus": session_count_by_bus,
        "session_starts_by_hour": dict(session_starts_by_hour),
        "session_ends_by_hour": dict(session_ends_by_hour),
        "final_energy_kwh": final_energy,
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

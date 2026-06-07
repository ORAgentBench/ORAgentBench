#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "urban_drainage_mpc_control"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6
REQUIRED_COLUMNS = ["scenario_id", "slot", "control_id", "volume_ml"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fobj:
        return list(csv.DictReader(fobj))


def number(row: dict[str, str], key: str) -> float:
    return float(row[key])


def integer(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def truthy(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    basins = {row["basin_id"]: row for row in read_csv(data_dir / "basins.csv")}
    controls = {row["control_id"]: row for row in read_csv(data_dir / "controls.csv")}
    groups = {row["group_id"]: row for row in read_csv(data_dir / "control_groups.csv")}
    group_duty_limits = read_csv(data_dir / "group_duty_limits.csv")
    districts = {row["district"]: row for row in read_csv(data_dir / "district_service.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    inflows = {
        (row["scenario_id"], row["basin_id"], integer(row, "slot")): number(row, "inflow_ml")
        for row in read_csv(data_dir / "scenario_inflows.csv")
    }
    availability = {
        (row["scenario_id"], row["control_id"], integer(row, "slot")): number(row, "capacity_multiplier")
        for row in read_csv(data_dir / "control_availability.csv")
    }
    outfall_limits = {
        (row["scenario_id"], row["outfall_id"], integer(row, "slot")): number(row, "max_release_ml")
        for row in read_csv(data_dir / "outfall_limits.csv")
    }
    treatment_capacity = {
        (row["scenario_id"], integer(row, "slot")): number(row, "max_treatment_ml")
        for row in read_csv(data_dir / "treatment_capacity.csv")
    }
    tariffs = {integer(row, "slot"): number(row, "price_per_kwh") for row in read_csv(data_dir / "energy_tariffs.csv")}
    return {
        "config": config,
        "basins": basins,
        "controls": controls,
        "groups": groups,
        "group_duty_limits": group_duty_limits,
        "districts": districts,
        "scenarios": scenarios,
        "inflows": inflows,
        "availability": availability,
        "outfall_limits": outfall_limits,
        "treatment_capacity": treatment_capacity,
        "tariffs": tariffs,
    }


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[dict[tuple[str, int, str], float], list[str]]:
    errors: list[str] = []
    plan: dict[tuple[str, int, str], float] = defaultdict(float)
    seen: set[tuple[str, int, str]] = set()
    horizon = int(data["config"]["planning_horizon_slots"])
    try:
        fobj = path.open(newline="", encoding="utf-8")
    except OSError as exc:
        return {}, [f"Could not open solution file: {exc}"]
    with fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            scenario_id = (row.get("scenario_id") or "").strip()
            control_id = (row.get("control_id") or "").strip()
            slot_text = (row.get("slot") or "").strip()
            volume_text = (row.get("volume_ml") or "").strip()
            if scenario_id not in data["scenarios"]:
                errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                continue
            if control_id not in data["controls"]:
                errors.append(f"Line {line_no}: unknown control_id {control_id}")
                continue
            try:
                slot = int(float(slot_text))
            except Exception:
                errors.append(f"Line {line_no}: slot must be an integer")
                continue
            if slot < 0 or slot >= horizon:
                errors.append(f"Line {line_no}: slot {slot} is outside the planning horizon")
                continue
            try:
                volume = float(volume_text)
            except Exception:
                errors.append(f"Line {line_no}: volume_ml must be numeric")
                continue
            if not math.isfinite(volume):
                errors.append(f"Line {line_no}: volume_ml must be finite")
                continue
            if volume < -EPS:
                errors.append(f"Line {line_no}: volume_ml must be nonnegative")
                continue
            key = (scenario_id, slot, control_id)
            if key in seen:
                errors.append(f"Line {line_no}: duplicate scenario-slot-control row {key}")
                continue
            seen.add(key)
            if volume > EPS:
                plan[key] = volume
    return plan, errors


def outfall_id(to_node: str) -> str | None:
    return to_node if to_node.startswith("O_") else None


def tail_cvar(cost_by_scenario: dict[str, float], probabilities: dict[str, float], tail_probability: float) -> float:
    remaining = max(tail_probability, EPS)
    weighted = 0.0
    for scenario_id, cost in sorted(cost_by_scenario.items(), key=lambda item: item[1], reverse=True):
        take = min(probabilities[scenario_id], remaining)
        weighted += take * cost
        remaining -= take
        if remaining <= EPS:
            break
    if remaining > EPS:
        worst = max(cost_by_scenario.values()) if cost_by_scenario else 0.0
        weighted += remaining * worst
    return weighted / max(tail_probability, EPS)


def evaluate_solution(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    tolerance = float(config["feasibility_tolerance"])
    horizon = int(config["planning_horizon_slots"])
    locked_slots = int(config["locked_nonanticipative_slots"])
    plan, errors = parse_solution(solution_path, data)

    scenario_ids = sorted(data["scenarios"])
    control_ids = sorted(data["controls"])
    basin_ids = sorted(data["basins"])

    for slot in range(locked_slots):
        for control_id in control_ids:
            reference = None
            for scenario_id in scenario_ids:
                value = plan.get((scenario_id, slot, control_id), 0.0)
                if reference is None:
                    reference = value
                elif abs(value - reference) > tolerance:
                    errors.append(
                        f"Locked slot mismatch for control {control_id}, slot {slot}: "
                        f"{scenario_id} has {value:.6f}, expected {reference:.6f}"
                    )

    scenario_costs: dict[str, float] = {}
    scenario_overflow: dict[str, float] = {}
    district_expected_overflow = defaultdict(float)

    for scenario_id in scenario_ids:
        probability = number(data["scenarios"][scenario_id], "probability")
        storage = {basin_id: number(data["basins"][basin_id], "initial_storage_ml") for basin_id in basin_ids}
        prev_volume = {control_id: 0.0 for control_id in control_ids}
        start_count = defaultdict(int)
        group_start_count = defaultdict(int)
        group_volume_by_slot = defaultdict(float)
        delayed_arrivals: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        scenario_cost = 0.0
        total_overflow = 0.0

        for slot in range(horizon):
            outgoing = defaultdict(float)
            incoming = defaultdict(float, delayed_arrivals.get(slot, {}))
            treatment_used = 0.0
            outfall_used = defaultdict(float)
            group_active = defaultdict(int)

            for control_id in control_ids:
                control = data["controls"][control_id]
                volume = plan.get((scenario_id, slot, control_id), 0.0)
                if volume <= tolerance:
                    volume = 0.0
                max_allowed = number(control, "max_volume_ml") * data["availability"][(scenario_id, control_id, slot)]
                if volume > max_allowed + tolerance:
                    errors.append(
                        f"{scenario_id} slot {slot}: {control_id} volume {volume:.6f} exceeds available capacity {max_allowed:.6f}"
                    )
                if 0.0 < volume < number(control, "min_positive_volume_ml") - tolerance:
                    errors.append(
                        f"{scenario_id} slot {slot}: {control_id} positive volume {volume:.6f} is below minimum run volume"
                    )
                if abs(volume - prev_volume[control_id]) > number(control, "ramp_volume_ml") + tolerance:
                    errors.append(
                        f"{scenario_id} slot {slot}: {control_id} ramp change exceeds limit"
                    )
                if volume > tolerance:
                    group_active[control["group_id"]] += 1
                    if prev_volume[control_id] <= tolerance:
                        start_count[control_id] += 1
                        group_start_count[control["group_id"]] += 1
                from_basin = control["from_basin"]
                to_node = control["to_node"]
                outgoing[from_basin] += volume
                group_volume_by_slot[(control["group_id"], slot)] += volume
                if to_node in data["basins"]:
                    arrival_slot = slot + integer(control, "travel_delay_slots")
                    if arrival_slot >= horizon and volume > tolerance:
                        errors.append(
                            f"{scenario_id} slot {slot}: {control_id} transfer to {to_node} arrives after the planning horizon"
                        )
                    elif arrival_slot <= slot:
                        incoming[to_node] += volume
                    else:
                        delayed_arrivals[arrival_slot][to_node] += volume
                elif to_node == "WWTP":
                    treatment_used += volume
                else:
                    outfall = outfall_id(to_node)
                    if outfall is not None:
                        outfall_used[outfall] += volume
                scenario_cost += volume * number(control, "energy_kwh_per_ml") * data["tariffs"][slot]
                scenario_cost += abs(volume - prev_volume[control_id]) * number(control, "movement_cost_per_ml")
                if prev_volume[control_id] <= tolerance and volume > tolerance:
                    scenario_cost += number(control, "start_cost")
                if (
                    slot < int(config["first_flush_slots"])
                    and truthy(control, "first_flush_sensitive")
                    and outfall_id(to_node) is not None
                ):
                    scenario_cost += volume * float(config["first_flush_release_penalty_per_ml"])
                prev_volume[control_id] = volume

            for group_id, active in group_active.items():
                max_active = integer(data["groups"][group_id], "max_active_controls_per_slot")
                if active > max_active:
                    errors.append(f"{scenario_id} slot {slot}: group {group_id} has {active} active controls, limit {max_active}")
            if treatment_used > data["treatment_capacity"][(scenario_id, slot)] + tolerance:
                errors.append(
                    f"{scenario_id} slot {slot}: WWTP volume {treatment_used:.6f} exceeds treatment capacity"
                )
            for outfall, volume in outfall_used.items():
                limit = data["outfall_limits"][(scenario_id, outfall, slot)]
                if volume > limit + tolerance:
                    errors.append(f"{scenario_id} slot {slot}: outfall {outfall} release {volume:.6f} exceeds limit {limit:.6f}")

            for basin_id in basin_ids:
                available = storage[basin_id] + data["inflows"][(scenario_id, basin_id, slot)]
                if outgoing[basin_id] > available + tolerance:
                    errors.append(
                        f"{scenario_id} slot {slot}: basin {basin_id} releases {outgoing[basin_id]:.6f} "
                        f"but only {available:.6f} is available before incoming transfers"
                    )
                next_storage = available - outgoing[basin_id] + incoming[basin_id]
                basin = data["basins"][basin_id]
                overflow = max(0.0, next_storage - number(basin, "capacity_ml"))
                if overflow > 0.0:
                    critical_multiplier = (
                        number(data["districts"][basin["district"]], "critical_multiplier")
                        if truthy(basin, "critical_asset")
                        else 1.0
                    )
                    scenario_cost += overflow * number(basin, "flood_damage_cost_per_ml") * critical_multiplier
                    if truthy(basin, "combined_sewer"):
                        scenario_cost += overflow * number(basin, "pollution_cost_per_ml")
                    total_overflow += overflow
                    district_expected_overflow[basin["district"]] += probability * overflow
                storage[basin_id] = min(number(basin, "capacity_ml"), max(0.0, next_storage - overflow))

        for control_id in control_ids:
            limit = integer(data["controls"][control_id], "max_starts")
            if start_count[control_id] > limit:
                errors.append(f"{scenario_id}: control {control_id} uses {start_count[control_id]} starts, limit {limit}")
        for group_id, count in group_start_count.items():
            limit = integer(data["groups"][group_id], "max_group_starts_per_scenario")
            if count > limit:
                errors.append(f"{scenario_id}: group {group_id} uses {count} starts, limit {limit}")
        for row in data["group_duty_limits"]:
            group_id = row["group_id"]
            window = integer(row, "window_slots")
            max_volume = number(row, "max_volume_ml")
            for end_slot in range(horizon):
                start_slot = max(0, end_slot - window + 1)
                used = sum(group_volume_by_slot[(group_id, slot)] for slot in range(start_slot, end_slot + 1))
                if used > max_volume + tolerance:
                    errors.append(
                        f"{scenario_id}: group {group_id} rolling volume {used:.6f} over slots "
                        f"{start_slot}-{end_slot} exceeds {max_volume:.6f}"
                    )
        for basin_id, value in storage.items():
            basin = data["basins"][basin_id]
            excess_final = max(0.0, value - number(basin, "target_final_storage_ml"))
            scenario_cost += excess_final * float(config["final_storage_penalty_per_ml"])

        scenario_costs[scenario_id] = scenario_cost
        scenario_overflow[scenario_id] = total_overflow

    district_penalty = 0.0
    district_details = {}
    for district, service in data["districts"].items():
        overflow = district_expected_overflow[district]
        excess = max(0.0, overflow - number(service, "expected_overflow_target_ml"))
        penalty = excess * float(config["district_overflow_penalty_per_ml"]) * number(service, "critical_multiplier")
        district_penalty += penalty
        district_details[district] = {
            "expected_overflow_ml": overflow,
            "target_ml": number(service, "expected_overflow_target_ml"),
            "penalty": penalty,
        }

    probabilities = {sid: number(row, "probability") for sid, row in data["scenarios"].items()}
    expected_cost = sum(probabilities[sid] * scenario_costs[sid] for sid in scenario_ids)
    cvar = tail_cvar(scenario_costs, probabilities, float(config["cvar_tail_probability"]))
    objective = expected_cost + float(config["tail_risk_weight"]) * cvar + district_penalty

    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "objective": objective,
        "total_cost": objective,
        "expected_cost": expected_cost,
        "tail_cvar_cost": cvar,
        "district_penalty": district_penalty,
        "scenario_costs": scenario_costs,
        "scenario_overflow_ml": scenario_overflow,
        "district_overflow": district_details,
        "errors": errors[:250],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate_solution(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

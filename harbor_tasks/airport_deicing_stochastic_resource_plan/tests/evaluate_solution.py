#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "airport_deicing_stochastic_resource_plan"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "zone_id", "scenario_id", "bank_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    zones = {r["zone_id"]: r for r in read_csv(data_dir / "zones.csv")}
    banks = {r["bank_id"]: r for r in read_csv(data_dir / "flight_banks.csv")}
    scenarios = {r["scenario_id"]: r for r in read_csv(data_dir / "scenarios.csv")}
    demand = {}
    for row in read_csv(data_dir / "scenario_bank_demand.csv"):
        scenario_id = row["scenario_id"]
        for bank_id in banks:
            demand[scenario_id, bank_id] = int(row[bank_id])
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {"zones": zones, "banks": banks, "scenarios": scenarios, "demand": demand, "config": config}


def is_integer(value: float, tol: float) -> bool:
    return abs(value - round(value)) <= tol


def zone_can_serve(zone: dict[str, str], bank: dict[str, str]) -> bool:
    if int(zone["max_class_rank"]) < int(bank["class_rank"]):
        return False
    return zone["side"] in {bank["side"], "central", "overflow"}


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    errors: list[str] = []
    trucks: dict[str, float] = defaultdict(float)
    type_i: dict[str, float] = defaultdict(float)
    type_iv: dict[str, float] = defaultdict(float)
    serve: dict[tuple[str, str, str], float] = defaultdict(float)
    seen: set[tuple[str, str, str, str]] = set()

    try:
        with solution_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                return {
                    "environment": ENV_NAME,
                    "feasible": False,
                    "errors": [f"Solution columns must be exactly {COLUMNS}"],
                    "error_count": 1,
                }
            for line, row in enumerate(reader, start=2):
                rt = row["row_type"].strip()
                zone_id = row["zone_id"].strip()
                scenario_id = row["scenario_id"].strip()
                bank_id = row["bank_id"].strip()
                key = (rt, zone_id, scenario_id, bank_id)
                if key in seen:
                    errors.append(f"Line {line}: duplicate row key {key}")
                    continue
                seen.add(key)
                try:
                    value = float(row["value"])
                except ValueError:
                    errors.append(f"Line {line}: value not numeric")
                    continue
                if value < -tol:
                    errors.append(f"Line {line}: negative value")
                    continue
                if rt in {"truck", "type_i", "type_iv"}:
                    if zone_id not in data["zones"] or scenario_id or bank_id:
                        errors.append(f"Line {line}: invalid staging row fields")
                        continue
                    if rt == "truck":
                        if not is_integer(value, tol):
                            errors.append(f"Line {line}: truck value must be integer")
                            continue
                        trucks[zone_id] += round(value)
                    elif rt == "type_i":
                        type_i[zone_id] += value
                    else:
                        type_iv[zone_id] += value
                elif rt == "serve":
                    if zone_id not in data["zones"] or scenario_id not in data["scenarios"] or bank_id not in data["banks"]:
                        errors.append(f"Line {line}: invalid serve row fields")
                        continue
                    if not is_integer(value, tol):
                        errors.append(f"Line {line}: served flights must be integer")
                        continue
                    serve[scenario_id, bank_id, zone_id] += round(value)
                else:
                    errors.append(f"Line {line}: unknown row_type {rt}")
    except FileNotFoundError:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Solution file not found: {solution_path}"],
            "error_count": 1,
        }

    for zone_id in data["zones"]:
        if zone_id not in trucks:
            errors.append(f"{zone_id} missing truck row")
        if zone_id not in type_i:
            errors.append(f"{zone_id} missing type_i row")
        if zone_id not in type_iv:
            errors.append(f"{zone_id} missing type_iv row")

    total_trucks = sum(trucks.values())
    total_i = sum(type_i.values())
    total_iv = sum(type_iv.values())
    if total_trucks > float(data["config"]["total_trucks"]) + tol:
        errors.append("total staged trucks exceed airport budget")
    if total_i > float(data["config"]["total_type_i_gallons"]) + tol:
        errors.append("total Type I fluid exceeds airport budget")
    if total_iv > float(data["config"]["total_type_iv_gallons"]) + tol:
        errors.append("total Type IV fluid exceeds airport budget")
    for zone_id, zone in data["zones"].items():
        if trucks[zone_id] > float(zone["truck_slots"]) + tol:
            errors.append(f"{zone_id} exceeds truck slots")
        if type_i[zone_id] > float(zone["type_i_storage_gal"]) + tol:
            errors.append(f"{zone_id} exceeds Type I storage")
        if type_iv[zone_id] > float(zone["type_iv_storage_gal"]) + tol:
            errors.append(f"{zone_id} exceeds Type IV storage")

    staging_cost = (
        total_trucks * float(data["config"]["truck_staging_cost"])
        + total_i * float(data["config"]["type_i_staging_cost_per_gallon"])
        + total_iv * float(data["config"]["type_iv_staging_cost_per_gallon"])
    )
    expected_operating_cost = 0.0
    worst_critical_shortfall = 0.0
    scenario_details = {}

    for scenario_id, scenario in data["scenarios"].items():
        probability = float(scenario["probability"])
        scenario_cost = 0.0
        critical_shortfall = 0.0
        zone_work = defaultdict(float)
        zone_i = defaultdict(float)
        zone_iv = defaultdict(float)
        served_by_bank = defaultdict(float)
        runoff_exposure = 0.0

        for (s, bank_id, zone_id), qty in serve.items():
            if s != scenario_id:
                continue
            bank = data["banks"][bank_id]
            zone = data["zones"][zone_id]
            if not zone_can_serve(zone, bank):
                errors.append(f"{scenario_id},{bank_id},{zone_id} is not an eligible deicing assignment")
            demand = data["demand"][scenario_id, bank_id]
            served_by_bank[bank_id] += qty
            zone_work[zone_id] += qty * float(bank["service_min_per_flight"]) * float(scenario["service_time_multiplier"])
            zone_i[zone_id] += qty * float(bank["type_i_gal_per_flight"]) * float(scenario["fluid_use_multiplier"])
            zone_iv[zone_id] += qty * float(bank["type_iv_gal_per_flight"]) * float(scenario["fluid_use_multiplier"])
            scenario_cost += qty * float(bank["delay_penalty_per_flight"]) * float(zone["taxi_delay_min"]) / 10.0
            if qty > demand + tol:
                errors.append(f"{scenario_id},{bank_id} service exceeds demand")

        for bank_id, bank in data["banks"].items():
            demand = data["demand"][scenario_id, bank_id]
            served = served_by_bank[bank_id]
            if served > demand + tol:
                errors.append(f"{scenario_id},{bank_id} total service exceeds demand")
            floor = float(bank["min_service_rate"]) * demand
            if served + tol < floor:
                errors.append(f"{scenario_id},{bank_id} misses minimum service rate")
            unserved = max(0.0, demand - served)
            scenario_cost += unserved * float(bank["cancel_penalty_per_flight"])
            critical_shortfall += unserved

        for zone_id, zone in data["zones"].items():
            work_cap = trucks[zone_id] * float(data["config"]["shift_minutes"])
            if zone_work[zone_id] > work_cap + tol:
                errors.append(f"{scenario_id},{zone_id} exceeds truck work minutes")
            if zone_i[zone_id] > type_i[zone_id] + tol:
                errors.append(f"{scenario_id},{zone_id} exceeds staged Type I fluid")
            if zone_iv[zone_id] > type_iv[zone_id] + tol:
                errors.append(f"{scenario_id},{zone_id} exceeds staged Type IV fluid")
            capture_gap = 1.0 - float(zone["glycol_capture_rate"])
            runoff = (zone_i[zone_id] + zone_iv[zone_id]) * capture_gap * float(scenario["runoff_multiplier"])
            runoff_exposure += runoff
        scenario_cost += runoff_exposure * float(data["config"]["runoff_penalty_per_gallon"])
        expected_operating_cost += probability * scenario_cost
        worst_critical_shortfall = max(worst_critical_shortfall, critical_shortfall)
        scenario_details[scenario_id] = {
            "operating_cost": scenario_cost,
            "runoff_exposure_gal": runoff_exposure,
            "critical_shortfall": critical_shortfall,
        }

    probability_sum = sum(float(s["probability"]) for s in data["scenarios"].values())
    if abs(probability_sum - 1.0) > 1e-6:
        errors.append("scenario probabilities do not sum to 1")

    tail_cost = worst_critical_shortfall * float(data["config"]["critical_tail_penalty"])
    objective = staging_cost + expected_operating_cost + tail_cost
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "staging_cost": staging_cost,
        "expected_operating_cost": expected_operating_cost,
        "critical_tail_cost": tail_cost,
        "worst_critical_shortfall": worst_critical_shortfall,
        "total_trucks": total_trucks,
        "total_type_i_gallons": total_i,
        "total_type_iv_gallons": total_iv,
        "scenario_details": scenario_details,
        "errors": errors[:200],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

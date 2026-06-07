#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "container_gate_dro_appointment_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6
REQUIRED_COLUMNS = ["row_type", "scenario_id", "slot_id", "class_id", "block_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open(encoding="utf-8") as fobj:
        config = json.load(fobj)
    data: dict[str, Any] = {
        "config": config,
        "slots": {r["slot_id"]: r for r in read_csv(data_dir / "time_slots.csv")},
        "classes": {r["class_id"]: r for r in read_csv(data_dir / "truck_classes.csv")},
        "blocks": {r["block_id"]: r for r in read_csv(data_dir / "yard_blocks.csv")},
        "scenarios": {r["scenario_id"]: r for r in read_csv(data_dir / "scenarios.csv")},
    }
    data["eligibility"] = {
        (r["class_id"], r["block_id"]): r for r in read_csv(data_dir / "class_block_eligibility.csv")
    }
    data["demand"] = {
        (r["scenario_id"], r["slot_id"], r["class_id"]): i(r, "requested_trucks")
        for r in read_csv(data_dir / "scenario_demand.csv")
    }
    data["block_capacity_multiplier"] = {
        (r["scenario_id"], r["slot_id"], r["block_id"]): f(r, "capacity_multiplier")
        for r in read_csv(data_dir / "scenario_block_capacity.csv")
    }
    data["mix_limits"] = read_csv(data_dir / "slot_class_mix_limits.csv")
    data["team_pool_limits"] = read_csv(data_dir / "team_pool_limits.csv")
    data["service_commitments"] = read_csv(data_dir / "scenario_service_commitments.csv")
    return data


def ordered_slots(data: dict[str, Any]) -> list[str]:
    return sorted(data["slots"], key=lambda sid: i(data["slots"][sid], "slot_index"))


def slot_index(data: dict[str, Any], slot_id: str) -> int:
    return i(data["slots"][slot_id], "slot_index")


def allowed_slots(row: dict[str, str]) -> set[str]:
    return {part for part in row["allowed_slots"].split("|") if part}


def scenario_probability(data: dict[str, Any], scenario_id: str) -> float:
    return f(data["scenarios"][scenario_id], "probability")


def parse_int_value(text: str, line_no: int, errors: list[str]) -> int:
    if text == "":
        errors.append(f"Line {line_no}: value is required")
        return 0
    try:
        raw = float(text)
    except ValueError:
        errors.append(f"Line {line_no}: value must be numeric")
        return 0
    if not math.isfinite(raw):
        errors.append(f"Line {line_no}: value must be finite")
        return 0
    if raw < -EPS:
        errors.append(f"Line {line_no}: value must be nonnegative")
    rounded = int(round(raw))
    if abs(raw - rounded) > 1e-5:
        errors.append(f"Line {line_no}: value must be an integer truck/team count")
    return max(0, rounded)


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[str, dict[tuple[str, ...], int]], list[str]]:
    parsed = {
        "quota": {},
        "team": {},
        "admit": {},
        "service": {},
    }
    errors: list[str] = []
    allowed_types = set(parsed)
    with solution_path.open(newline="", encoding="utf-8") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return parsed, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip()
            scenario_id = (row.get("scenario_id") or "").strip()
            slot_id = (row.get("slot_id") or "").strip()
            class_id = (row.get("class_id") or "").strip()
            block_id = (row.get("block_id") or "").strip()
            value = parse_int_value((row.get("value") or "").strip(), line_no, errors)

            if row_type not in allowed_types:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")
                continue
            if slot_id not in data["slots"]:
                errors.append(f"Line {line_no}: unknown slot_id {slot_id}")
                continue

            if row_type == "quota":
                if scenario_id or block_id:
                    errors.append(f"Line {line_no}: quota rows must leave scenario_id and block_id blank")
                    continue
                if class_id not in data["classes"]:
                    errors.append(f"Line {line_no}: unknown class_id {class_id}")
                    continue
                key = (slot_id, class_id)
            elif row_type == "team":
                if scenario_id or class_id:
                    errors.append(f"Line {line_no}: team rows must leave scenario_id and class_id blank")
                    continue
                if block_id not in data["blocks"]:
                    errors.append(f"Line {line_no}: unknown block_id {block_id}")
                    continue
                key = (slot_id, block_id)
            elif row_type == "admit":
                if block_id:
                    errors.append(f"Line {line_no}: admit rows must leave block_id blank")
                    continue
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if class_id not in data["classes"]:
                    errors.append(f"Line {line_no}: unknown class_id {class_id}")
                    continue
                key = (scenario_id, slot_id, class_id)
            else:
                if scenario_id not in data["scenarios"]:
                    errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                    continue
                if class_id not in data["classes"]:
                    errors.append(f"Line {line_no}: unknown class_id {class_id}")
                    continue
                if block_id not in data["blocks"]:
                    errors.append(f"Line {line_no}: unknown block_id {block_id}")
                    continue
                key = (scenario_id, slot_id, class_id, block_id)

            if key in parsed[row_type]:
                errors.append(f"Line {line_no}: duplicate {row_type} key {key}")
            parsed[row_type][key] = value
    return parsed, errors


def empirical_cvar(costs: dict[str, float], data: dict[str, Any]) -> float:
    alpha = float(data["config"]["tail_risk_alpha"])
    tail_mass = max(1.0 - alpha, EPS)
    ordered = sorted(costs.items(), key=lambda item: item[1])
    cumulative = 0.0
    tail_total = 0.0
    remaining = tail_mass
    for scenario_id, cost in ordered:
        probability = scenario_probability(data, scenario_id)
        next_cumulative = cumulative + probability
        if next_cumulative > alpha + EPS:
            mass = min(probability, next_cumulative - alpha, remaining)
            tail_total += mass * cost
            remaining -= mass
            if remaining <= EPS:
                break
        cumulative = next_cumulative
    return tail_total / tail_mass


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    parsed, errors = parse_solution(solution_path, data)
    if errors:
        return {"feasible": False, "errors": errors[:100], "error_count": len(errors)}

    slots = ordered_slots(data)
    config = data["config"]
    quota = defaultdict(int, parsed["quota"])
    team = defaultdict(int, parsed["team"])
    admit = defaultdict(int, parsed["admit"])
    service = defaultdict(int, parsed["service"])

    fixed_cost = 0.0
    total_quota = 0
    previous_slot_quota: int | None = None
    for slot_id in slots:
        slot_quota = sum(quota[(slot_id, cid)] for cid in data["classes"])
        total_quota += slot_quota
        if slot_quota + EPS < i(data["slots"][slot_id], "min_quota"):
            errors.append(f"{slot_id}: total quota below slot minimum")
        if previous_slot_quota is not None and abs(slot_quota - previous_slot_quota) > int(config["quota_ramp_limit"]):
            errors.append(f"{slot_id}: total quota ramp exceeds limit")
        previous_slot_quota = slot_quota
        slot_teams = sum(team[(slot_id, bid)] for bid in data["blocks"])
        if slot_teams > int(config["max_extra_teams_per_slot"]):
            errors.append(f"{slot_id}: too many extra teams across yard blocks")
        for block_id, block in data["blocks"].items():
            teams = team[(slot_id, block_id)]
            if teams > i(block, "max_extra_teams"):
                errors.append(f"{slot_id} {block_id}: too many extra teams for block")
            fixed_cost += teams * float(config["extra_team_cost"])
        for pool in data["team_pool_limits"]:
            if pool["slot_id"] != slot_id:
                continue
            blocks = [part for part in pool["blocks"].split("|") if part]
            used = sum(team[(slot_id, block_id)] for block_id in blocks)
            if used > i(pool, "max_extra_teams"):
                errors.append(f"{slot_id} {pool['pool_id']}: shared team pool limit exceeded")
        for class_id, truck_class in data["classes"].items():
            q = quota[(slot_id, class_id)]
            if q and slot_id not in allowed_slots(truck_class):
                errors.append(f"{slot_id} {class_id}: quota offered outside allowed slots")
            fixed_cost += q * float(config["quota_admin_cost"])

    if total_quota < int(config["minimum_total_quota"]):
        errors.append("full-day quota total below minimum")
    if total_quota > int(config["maximum_total_quota"]):
        errors.append("full-day quota total above maximum")

    scenario_costs: dict[str, float] = {}
    scenario_unmet: dict[str, int] = {}
    scenario_peak_queue: dict[str, int] = {}
    scenario_service: dict[str, int] = {}

    for scenario_id, scenario in data["scenarios"].items():
        sc_cost = 0.0
        sc_unmet = 0
        sc_service = 0
        peak_queue = 0
        cumulative_admit_by_class = defaultdict(int)
        cumulative_service_by_class = defaultdict(int)

        for slot_id in slots:
            gate_capacity = math.floor(i(data["slots"][slot_id], "base_gate_capacity") * f(scenario, "gate_multiplier") + EPS)
            slot_admit = 0
            slot_reefer = 0
            slot_exposure = 0.0

            for class_id, truck_class in data["classes"].items():
                a = admit[(scenario_id, slot_id, class_id)]
                demand = data["demand"][(scenario_id, slot_id, class_id)]
                if a > demand:
                    errors.append(f"{scenario_id} {slot_id} {class_id}: admissions exceed demand")
                if a > quota[(slot_id, class_id)]:
                    errors.append(f"{scenario_id} {slot_id} {class_id}: admissions exceed first-stage quota")
                if a and slot_id not in allowed_slots(truck_class):
                    errors.append(f"{scenario_id} {slot_id} {class_id}: admissions outside allowed appointment slots")
                slot_admit += a
                if i(truck_class, "reefer_flag"):
                    slot_reefer += a
                slot_exposure += a * f(truck_class, "exposure_units")
                unmet = max(0, demand - a)
                sc_unmet += unmet
                sc_cost += unmet * f(truck_class, "shortage_penalty")
                cumulative_admit_by_class[class_id] += a

            if slot_admit > gate_capacity:
                errors.append(f"{scenario_id} {slot_id}: admissions exceed scenario-adjusted gate capacity")
            if slot_reefer > i(data["slots"][slot_id], "reefer_inspection_limit"):
                errors.append(f"{scenario_id} {slot_id}: reefer admissions exceed inspection limit")
            if slot_exposure > f(data["slots"][slot_id], "drayage_exposure_cap") + EPS:
                errors.append(f"{scenario_id} {slot_id}: drayage exposure cap exceeded")
            for mix in data["mix_limits"]:
                if mix["slot_id"] != slot_id:
                    continue
                classes = [part for part in mix["classes"].split("|") if part]
                mixed_admit = sum(admit[(scenario_id, slot_id, class_id)] for class_id in classes)
                if mixed_admit > i(mix, "max_admissions"):
                    errors.append(f"{scenario_id} {slot_id} {mix['rule_id']}: class mix limit exceeded")

            for block_id, block in data["blocks"].items():
                used_work = 0.0
                for class_id in data["classes"]:
                    s = service[(scenario_id, slot_id, class_id, block_id)]
                    if s == 0:
                        continue
                    if (class_id, block_id) not in data["eligibility"]:
                        errors.append(f"{scenario_id} {slot_id} {class_id} {block_id}: ineligible class-block service")
                        continue
                    truck_class = data["classes"][class_id]
                    if slot_index(data, slot_id) > i(truck_class, "latest_service_slot"):
                        errors.append(f"{scenario_id} {slot_id} {class_id}: service after latest allowed slot")
                    elig = data["eligibility"][(class_id, block_id)]
                    used_work += s * f(elig, "work_units")
                    sc_cost += s * f(elig, "handling_cost")
                    sc_service += s
                    cumulative_service_by_class[class_id] += s
                base = f(block, "base_work_units")
                capacity = (base + team[(slot_id, block_id)] * float(config["team_work_unit_gain"]))
                capacity *= data["block_capacity_multiplier"][(scenario_id, slot_id, block_id)]
                if used_work > capacity + EPS:
                    errors.append(f"{scenario_id} {slot_id} {block_id}: yard work capacity exceeded")

            total_queue = 0
            for class_id, truck_class in data["classes"].items():
                if cumulative_service_by_class[class_id] > cumulative_admit_by_class[class_id] + EPS:
                    errors.append(f"{scenario_id} {slot_id} {class_id}: service occurs before admission")
                queue = cumulative_admit_by_class[class_id] - cumulative_service_by_class[class_id]
                if queue < -EPS:
                    errors.append(f"{scenario_id} {slot_id} {class_id}: negative queue")
                queue = max(0, queue)
                total_queue += queue
                sc_cost += queue * f(truck_class, "waiting_cost_per_slot")
                if i(truck_class, "cutoff_zero_queue") and slot_index(data, slot_id) >= i(truck_class, "latest_service_slot") and queue > 0:
                    errors.append(f"{scenario_id} {slot_id} {class_id}: cutoff class still queued")
            if total_queue > i(data["slots"][slot_id], "queue_limit_trucks"):
                errors.append(f"{scenario_id} {slot_id}: terminal queue exceeds slot limit")
            peak_queue = max(peak_queue, total_queue)

            for commitment in data["service_commitments"]:
                if commitment["scenario_id"] != scenario_id or commitment["by_slot_id"] != slot_id:
                    continue
                class_id = commitment["class_id"]
                if cumulative_service_by_class[class_id] < i(commitment, "min_served_trucks"):
                    errors.append(
                        f"{scenario_id} {slot_id} {class_id}: scenario service commitment not met"
                    )

        for class_id in data["classes"]:
            if cumulative_service_by_class[class_id] != cumulative_admit_by_class[class_id]:
                errors.append(f"{scenario_id} {class_id}: end-of-day service does not match admissions")

        scenario_costs[scenario_id] = sc_cost
        scenario_unmet[scenario_id] = sc_unmet
        scenario_peak_queue[scenario_id] = peak_queue
        scenario_service[scenario_id] = sc_service

    if errors:
        return {"feasible": False, "errors": errors[:100], "error_count": len(errors)}

    expected = sum(scenario_probability(data, sid) * cost for sid, cost in scenario_costs.items())
    cvar = empirical_cvar(scenario_costs, data)
    objective = fixed_cost + expected + float(config["tail_risk_weight"]) * cvar

    return {
        "feasible": True,
        "errors": [],
        "error_count": 0,
        "objective": objective,
        "total_cost": objective,
        "fixed_cost": fixed_cost,
        "expected_scenario_cost": expected,
        "tail_cvar_cost": cvar,
        "tail_risk_weight": float(config["tail_risk_weight"]),
        "scenario_costs": scenario_costs,
        "scenario_unmet_trucks": scenario_unmet,
        "scenario_peak_queue_trucks": scenario_peak_queue,
        "scenario_served_trucks": scenario_service,
        "total_quota": total_quota,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(validate_and_score(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

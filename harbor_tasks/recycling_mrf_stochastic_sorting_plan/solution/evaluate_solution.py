#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

ENV_NAME = "recycling_mrf_stochastic_sorting_plan"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "line_id", "scenario_id", "batch_id", "commodity_id", "value"]
SHARE_COLUMNS = {
    "OCC": "occ_share",
    "MIXPAPER": "mixed_paper_share",
    "PET": "pet_share",
    "HDPE": "hdpe_share",
    "ALUM": "alum_share",
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    lines = {row["line_id"]: row for row in read_csv(data_dir / "sorting_lines.csv")}
    commodities = {row["commodity_id"]: row for row in read_csv(data_dir / "commodities.csv")}
    batches = {row["batch_id"]: row for row in read_csv(data_dir / "inbound_batches.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    recovery = {
        (row["line_id"], row["commodity_id"]): float(row["recovery_efficiency"])
        for row in read_csv(data_dir / "line_commodity_recovery.csv")
    }
    quality = {
        (row["scenario_id"], row["batch_id"]): row
        for row in read_csv(data_dir / "scenario_batch_quality.csv")
    }
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "lines": lines,
        "commodities": commodities,
        "batches": batches,
        "scenarios": scenarios,
        "recovery": recovery,
        "quality": quality,
        "config": config,
    }


def is_integer(value: float, tol: float) -> bool:
    return abs(value - round(value)) <= tol


def is_increment(value: float, increment: float, tol: float) -> bool:
    return abs(value / increment - round(value / increment)) <= tol


def eligible(line: dict[str, str], batch: dict[str, str]) -> bool:
    if batch["stream"] not in set(line["accepts_streams"].split(";")):
        return False
    if batch["wet_stream"] == "1" and line["wet_stream_allowed"] != "1":
        return False
    return True


def qc_required(batch: dict[str, str]) -> int:
    if batch["stream"] == "mixed":
        return 3
    if batch["high_contamination_risk"] == "1":
        return 2
    return 0


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    increment = float(data["config"]["ton_increment"])
    errors: list[str] = []
    open_line: dict[str, float] = defaultdict(float)
    labor_hours: dict[str, float] = defaultdict(float)
    qc_tests: dict[str, float] = defaultdict(float)
    process: dict[tuple[str, str, str], float] = defaultdict(float)
    sell: dict[tuple[str, str], float] = defaultdict(float)
    seen: set[tuple[str, str, str, str, str]] = set()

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
            for line_no, row in enumerate(reader, start=2):
                rt = row["row_type"].strip()
                line_id = row["line_id"].strip()
                scenario_id = row["scenario_id"].strip()
                batch_id = row["batch_id"].strip()
                commodity_id = row["commodity_id"].strip()
                key = (rt, line_id, scenario_id, batch_id, commodity_id)
                if key in seen:
                    errors.append(f"Line {line_no}: duplicate row key {key}")
                    continue
                seen.add(key)
                try:
                    value = float(row["value"])
                except ValueError:
                    errors.append(f"Line {line_no}: value is not numeric")
                    continue
                if value < -tol:
                    errors.append(f"Line {line_no}: negative value")
                    continue
                if rt in {"open_line", "labor_hours", "qc_tests"}:
                    if line_id not in data["lines"] or scenario_id or batch_id or commodity_id:
                        errors.append(f"Line {line_no}: invalid first-stage row fields")
                        continue
                    if rt == "open_line":
                        if not is_integer(value, tol) or round(value) not in {0, 1}:
                            errors.append(f"Line {line_no}: open_line must be 0 or 1")
                            continue
                        open_line[line_id] += round(value)
                    elif rt == "labor_hours":
                        labor_hours[line_id] += value
                    else:
                        if not is_integer(value, tol):
                            errors.append(f"Line {line_no}: qc_tests must be integer")
                            continue
                        qc_tests[line_id] += round(value)
                elif rt == "process":
                    if line_id not in data["lines"] or scenario_id not in data["scenarios"] or batch_id not in data["batches"] or commodity_id:
                        errors.append(f"Line {line_no}: invalid process row fields")
                        continue
                    if not is_increment(value, increment, tol):
                        errors.append(f"Line {line_no}: process tons must use {increment}-ton increments")
                        continue
                    process[scenario_id, batch_id, line_id] += value
                elif rt == "sell":
                    if line_id or scenario_id not in data["scenarios"] or batch_id or commodity_id not in data["commodities"]:
                        errors.append(f"Line {line_no}: invalid sell row fields")
                        continue
                    sell[scenario_id, commodity_id] += value
                else:
                    errors.append(f"Line {line_no}: unknown row_type {rt}")
    except FileNotFoundError:
        return {
            "environment": ENV_NAME,
            "feasible": False,
            "errors": [f"Solution file not found: {solution_path}"],
            "error_count": 1,
        }

    for line_id in data["lines"]:
        if line_id not in open_line:
            errors.append(f"{line_id} missing open_line row")
        if line_id not in labor_hours:
            errors.append(f"{line_id} missing labor_hours row")
        if line_id not in qc_tests:
            errors.append(f"{line_id} missing qc_tests row")

    total_labor = sum(labor_hours.values())
    total_qc = sum(qc_tests.values())
    if total_labor > float(data["config"]["total_labor_hours_budget"]) + tol:
        errors.append("total labor hours exceed facility budget")
    if total_qc > float(data["config"]["total_qc_tests"]) + tol:
        errors.append("total quality-control tests exceed facility budget")

    open_fiber = sum(open_line[lid] for lid, row in data["lines"].items() if row["family"] == "fiber")
    open_plastic = sum(open_line[lid] for lid, row in data["lines"].items() if row["family"] == "plastic")
    open_container = sum(open_line[lid] for lid, row in data["lines"].items() if row["family"] in {"metal", "glass_metal", "mixed"})
    if open_fiber + tol < float(data["config"]["required_open_fiber_lines"]):
        errors.append("too few fiber-capable lines are open")
    if open_plastic + tol < float(data["config"]["required_open_plastic_lines"]):
        errors.append("too few plastic-capable lines are open")
    if open_container + tol < float(data["config"]["required_open_container_lines"]):
        errors.append("too few container-capable lines are open")

    fixed_cost = 0.0
    labor_cost = total_labor * float(data["config"]["labor_cost_per_hour"])
    qc_cost = total_qc * float(data["config"]["qc_test_cost"])
    for line_id, line in data["lines"].items():
        if open_line[line_id] > 1 + tol:
            errors.append(f"{line_id} has multiple open_line units")
        fixed_cost += open_line[line_id] * float(line["fixed_cost"])
        if labor_hours[line_id] > float(line["max_labor_hours"]) * open_line[line_id] + tol:
            errors.append(f"{line_id} labor exceeds line maximum or is assigned to a closed line")
        if labor_hours[line_id] + tol < float(line["min_labor_hours"]) * open_line[line_id]:
            errors.append(f"{line_id} open line misses minimum labor hours")
        if qc_tests[line_id] > float(line["max_qc_tests"]) * open_line[line_id] + tol:
            errors.append(f"{line_id} QC tests exceed line maximum or are assigned to a closed line")
        if qc_tests[line_id] + tol < float(line["min_qc_tests"]) * open_line[line_id]:
            errors.append(f"{line_id} open line misses minimum QC tests")

    expected_margin = 0.0
    worst_priority_shortfall = 0.0
    scenario_details = {}
    for scenario_id, scenario in data["scenarios"].items():
        probability = float(scenario["probability"])
        labor_multiplier = float(scenario["labor_multiplier"])
        recovery_multiplier = float(scenario["recovery_multiplier"])
        demand_multiplier = float(scenario["demand_multiplier"])
        line_tons = defaultdict(float)
        line_labor = defaultdict(float)
        batch_processed = defaultdict(float)
        recovered = defaultdict(float)
        processed_cost = 0.0
        residue_cost = 0.0

        for (s, batch_id, line_id), tons in process.items():
            if s != scenario_id:
                continue
            batch = data["batches"][batch_id]
            line = data["lines"][line_id]
            quality = data["quality"][scenario_id, batch_id]
            if not eligible(line, batch):
                errors.append(f"{scenario_id},{batch_id},{line_id} is not eligible")
            req = qc_required(batch)
            if tons > tol and qc_tests[line_id] + tol < req:
                errors.append(f"{scenario_id},{batch_id},{line_id} lacks required QC tests")
            line_tons[line_id] += tons
            batch_processed[batch_id] += tons
            line_labor[line_id] += float(line["base_labor_hours"]) * 0.0 + tons * float(line["labor_hours_per_ton"]) * labor_multiplier
            processed_cost += tons * float(line["variable_cost_per_ton"])
            clean_from_row = 0.0
            for commodity_id, share_col in SHARE_COLUMNS.items():
                clean = tons * float(quality[share_col]) * data["recovery"][line_id, commodity_id] * recovery_multiplier
                recovered[commodity_id] += clean
                clean_from_row += clean
            residue = max(0.0, tons - clean_from_row)
            residue_cost += residue * float(data["config"]["residue_disposal_cost_per_ton"])

        for line_id, line in data["lines"].items():
            cap = float(line["capacity_tons"]) * float(scenario["volume_multiplier"]) * open_line[line_id]
            if line_tons[line_id] > cap + tol:
                errors.append(f"{scenario_id},{line_id} exceeds scenario-adjusted capacity")
            line_labor[line_id] += float(line["base_labor_hours"]) * open_line[line_id]
            if line_labor[line_id] > labor_hours[line_id] + tol:
                errors.append(f"{scenario_id},{line_id} exceeds assigned labor hours")
            if open_line[line_id] > 0.5 and line_tons[line_id] + tol < float(line["min_open_tons"]):
                errors.append(f"{scenario_id},{line_id} is open but below minimum operating tons")

        unprocessed_penalty = 0.0
        for batch_id, batch in data["batches"].items():
            available = float(data["quality"][scenario_id, batch_id]["available_tons"])
            if batch_processed[batch_id] > available + tol:
                errors.append(f"{scenario_id},{batch_id} processed tons exceed available tons")
            floor = float(batch["must_process_rate"]) * available
            if batch_processed[batch_id] + tol < floor:
                errors.append(f"{scenario_id},{batch_id} misses municipal priority processing floor")
            unprocessed = max(0.0, available - batch_processed[batch_id])
            penalty = (
                float(data["config"]["unprocessed_priority_penalty_per_ton"])
                if batch["municipal_priority"] == "1"
                else float(data["config"]["unprocessed_regular_penalty_per_ton"])
            )
            unprocessed_penalty += unprocessed * penalty

        revenue = 0.0
        contract_penalty = 0.0
        priority_shortfall = 0.0
        for commodity_id, commodity in data["commodities"].items():
            shipped = sell[scenario_id, commodity_id]
            cap = float(commodity["contract_max_tons"]) * demand_multiplier
            floor = float(commodity["contract_floor_tons"]) * demand_multiplier
            if shipped > recovered[commodity_id] + tol:
                errors.append(f"{scenario_id},{commodity_id} sales exceed recovered clean tons")
            if shipped > cap + tol:
                errors.append(f"{scenario_id},{commodity_id} sales exceed contract cap")
            shortfall = max(0.0, floor - shipped)
            revenue += shipped * float(commodity["price_per_ton"])
            contract_penalty += shortfall * float(commodity["shortfall_penalty_per_ton"])
            if commodity["priority_contract"] == "1":
                priority_shortfall += shortfall
        worst_priority_shortfall = max(worst_priority_shortfall, priority_shortfall)
        scenario_margin = revenue - processed_cost - residue_cost - unprocessed_penalty - contract_penalty
        expected_margin += probability * scenario_margin
        scenario_details[scenario_id] = {
            "margin": scenario_margin,
            "revenue": revenue,
            "processed_cost": processed_cost,
            "residue_cost": residue_cost,
            "unprocessed_penalty": unprocessed_penalty,
            "contract_penalty": contract_penalty,
            "priority_shortfall": priority_shortfall,
            "processed_tons": sum(line_tons.values()),
        }

    probability_sum = sum(float(s["probability"]) for s in data["scenarios"].values())
    if abs(probability_sum - 1.0) > 1e-6:
        errors.append("scenario probabilities do not sum to 1")

    tail_cost = worst_priority_shortfall * float(data["config"]["tail_contract_shortfall_penalty"])
    first_stage_cost = fixed_cost + labor_cost + qc_cost
    objective = expected_margin - first_stage_cost - tail_cost
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "profit": objective,
        "total_profit": objective,
        "expected_margin_before_first_stage": expected_margin,
        "first_stage_cost": first_stage_cost,
        "fixed_cost": fixed_cost,
        "labor_cost": labor_cost,
        "qc_cost": qc_cost,
        "tail_cost": tail_cost,
        "worst_priority_shortfall": worst_priority_shortfall,
        "total_labor_hours": total_labor,
        "total_qc_tests": total_qc,
        "open_lines": sum(open_line.values()),
        "scenario_details": scenario_details,
        "errors": errors[:50],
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

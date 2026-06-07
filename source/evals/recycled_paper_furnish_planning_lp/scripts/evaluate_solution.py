#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "recycled_paper_furnish_planning_lp"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "scenario_id", "week", "machine_id", "grade_id", "source_id", "value"]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    d = env_dir / "data"
    sources = {r["source_id"]: r for r in read_csv(d / "fiber_sources.csv")}
    grades = {r["grade_id"]: r for r in read_csv(d / "product_grades.csv")}
    machines = {r["machine_id"]: r for r in read_csv(d / "machines.csv")}
    mg = {(r["machine_id"], r["grade_id"]): r for r in read_csv(d / "machine_grade_capacity.csv")}
    bans = {(r["grade_id"], r["source_id"]) for r in read_csv(d / "source_grade_bans.csv")}
    weeks = {int(r["week"]): r for r in read_csv(d / "weeks.csv")}
    base_demand = {(int(r["week"]), r["grade_id"]): float(r["base_demand_tonnes"]) for r in read_csv(d / "base_demand.csv")}
    initial = {r["grade_id"]: float(r["initial_inventory_tonnes"]) for r in read_csv(d / "initial_inventory.csv")}
    contracts = {(int(r["week"]), r["source_id"]): r for r in read_csv(d / "fiber_contract_limits.csv")}
    scenarios = {r["scenario_id"]: r for r in read_csv(d / "scenarios.csv")}
    demand_mult = {(r["scenario_id"], int(r["week"]), r["grade_id"]): float(r["demand_multiplier"]) for r in read_csv(d / "scenario_demand.csv")}
    quality = {(r["scenario_id"], r["source_id"]): r for r in read_csv(d / "scenario_source_quality.csv")}
    spot = {(r["scenario_id"], int(r["week"]), r["source_id"]): r for r in read_csv(d / "scenario_spot_supply.csv")}
    cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
    return {
        "sources": sources,
        "grades": grades,
        "machines": machines,
        "machine_grade": mg,
        "bans": bans,
        "weeks": weeks,
        "base_demand": base_demand,
        "initial": initial,
        "contracts": contracts,
        "scenarios": scenarios,
        "demand_mult": demand_mult,
        "quality": quality,
        "spot": spot,
        "config": cfg,
    }


def weighted_cvar(values: dict[str, float], probs: dict[str, float], alpha: float) -> float:
    best = None
    for z in values.values():
        score = z + sum(probs[s] * max(values[s] - z, 0.0) for s in values) / max(1e-12, 1.0 - alpha)
        if best is None or score < best:
            best = score
    return float(best or 0.0)


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    errors: list[str] = []
    contract = defaultdict(float)
    spot = defaultdict(float)
    furnish = defaultdict(float)
    production = defaultdict(float)
    inventory = defaultdict(float)
    shortfall = defaultdict(float)
    seen = set()
    try:
        f = solution_path.open(newline="", encoding="utf-8")
    except OSError as exc:
        return {"environment": ENV_NAME, "feasible": False, "errors": [str(exc)], "error_count": 1}
    with f:
        reader = csv.DictReader(f)
        if reader.fieldnames != COLUMNS:
            return {"environment": ENV_NAME, "feasible": False, "errors": [f"Solution columns must be exactly {COLUMNS}"], "error_count": 1}
        for line, row in enumerate(reader, start=2):
            row_type = row["row_type"].strip()
            sid = row["scenario_id"].strip()
            week_raw = row["week"].strip()
            machine = row["machine_id"].strip()
            grade = row["grade_id"].strip()
            source = row["source_id"].strip()
            try:
                value = float(row["value"])
                week = int(week_raw)
            except ValueError:
                errors.append(f"Line {line}: invalid numeric week or value")
                continue
            if not math.isfinite(value) or value < -tol:
                errors.append(f"Line {line}: value must be finite and nonnegative")
                continue
            key = (row_type, sid, week, machine, grade, source)
            if key in seen:
                errors.append(f"Line {line}: duplicate key {key}")
                continue
            seen.add(key)
            if row_type == "contract":
                if sid or machine or grade or (week, source) not in data["contracts"]:
                    errors.append(f"Line {line}: invalid contract row")
                    continue
                contract[week, source] += value
            elif row_type == "spot":
                if machine or grade or sid not in data["scenarios"] or (sid, week, source) not in data["spot"]:
                    errors.append(f"Line {line}: invalid spot row")
                    continue
                spot[sid, week, source] += value
            elif row_type == "furnish":
                if sid not in data["scenarios"] or (machine, grade) not in data["machine_grade"] or source not in data["sources"]:
                    errors.append(f"Line {line}: invalid furnish row")
                    continue
                if (grade, source) in data["bans"]:
                    errors.append(f"Line {line}: banned source-grade combination")
                    continue
                furnish[sid, week, machine, grade, source] += value
            elif row_type == "production":
                if source or sid not in data["scenarios"] or (machine, grade) not in data["machine_grade"]:
                    errors.append(f"Line {line}: invalid production row")
                    continue
                production[sid, week, machine, grade] += value
            elif row_type == "inventory":
                if machine or source or sid not in data["scenarios"] or grade not in data["grades"]:
                    errors.append(f"Line {line}: invalid inventory row")
                    continue
                inventory[sid, week, grade] += value
            elif row_type == "shortfall":
                if machine or source or sid not in data["scenarios"] or grade not in data["grades"]:
                    errors.append(f"Line {line}: invalid shortfall row")
                    continue
                shortfall[sid, week, grade] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    for key, row in data["contracts"].items():
        value = contract[key]
        if value + tol < float(row["min_contract_tonnes"]):
            errors.append(f"Contract {key} below minimum")
        if value > float(row["max_contract_tonnes"]) + tol:
            errors.append(f"Contract {key} exceeds maximum")
    for key, row in data["spot"].items():
        if spot[key] > float(row["spot_available_tonnes"]) + tol:
            errors.append(f"Spot {key} exceeds availability")

    probs = {s: float(row["probability"]) for s, row in data["scenarios"].items()}
    fixed_contract_cost = sum(contract[k] * float(data["sources"][k[1]]["contract_cost_per_tonne"]) for k in contract)
    scenario_cost = {}
    recycled_sources = {s for s, r in data["sources"].items() if r["source_type"] == "recycled"}
    weeks = sorted(data["weeks"])
    for sid in data["scenarios"]:
        cost = fixed_contract_cost
        source_used = defaultdict(float)
        warehouse_used = defaultdict(float)
        for week in weeks:
            for machine in data["machines"]:
                prod_machine_week = 0.0
                chem = 0.0
                cod = 0.0
                for grade in data["grades"]:
                    if (machine, grade) not in data["machine_grade"]:
                        continue
                    prod = production[sid, week, machine, grade]
                    prod_machine_week += prod
                    if prod > float(data["machine_grade"][machine, grade]["max_weekly_tonnes"]) + tol:
                        errors.append(f"{sid},{week},{machine},{grade} exceeds lane capacity")
                    furnish_total = 0.0
                    brightness = 0.0
                    strength = 0.0
                    ash = 0.0
                    stickies = 0.0
                    recycled = 0.0
                    reject = 0.0
                    yielded = 0.0
                    for source in data["sources"]:
                        flow = furnish[sid, week, machine, grade, source]
                        if flow <= tol:
                            continue
                        source_used[week, source] += flow
                        src = data["sources"][source]
                        q = data["quality"][sid, source]
                        y = float(src["yield_rate"]) * float(q["yield_multiplier"])
                        furnish_total += flow
                        yielded += flow * y
                        brightness += flow * (float(src["brightness"]) + float(q["brightness_delta"]))
                        strength += flow * float(src["strength"]) * float(q["strength_multiplier"])
                        ash += flow * float(src["ash_pct"])
                        stickies += flow * float(src["stickies_ppm"]) * float(q["stickies_multiplier"])
                        reject += flow * float(src["reject_rate"])
                        if source in recycled_sources:
                            recycled += flow
                    if abs(yielded - prod) > max(tol, 1e-5 * max(1.0, prod)):
                        errors.append(f"{sid},{week},{machine},{grade} furnish yield does not match production")
                    if prod > tol:
                        gr = data["grades"][grade]
                        if brightness + tol < float(gr["min_brightness"]) * furnish_total:
                            errors.append(f"{sid},{week},{machine},{grade} misses brightness")
                        if strength + tol < float(gr["min_strength"]) * furnish_total:
                            errors.append(f"{sid},{week},{machine},{grade} misses strength")
                        if ash > float(gr["max_ash_pct"]) * furnish_total + tol:
                            errors.append(f"{sid},{week},{machine},{grade} exceeds ash")
                        if stickies > float(gr["max_stickies_ppm"]) * furnish_total + tol:
                            errors.append(f"{sid},{week},{machine},{grade} exceeds stickies")
                        if recycled + tol < float(gr["min_recycled_share"]) * furnish_total:
                            errors.append(f"{sid},{week},{machine},{grade} below recycled share")
                        if recycled > float(gr["max_recycled_share"]) * furnish_total + tol:
                            errors.append(f"{sid},{week},{machine},{grade} above recycled share")
                    chem += stickies * float(data["config"]["deinking_chemical_kg_per_stickies_ppm_tonne"])
                    cod += ash * float(data["config"]["cod_kg_per_ash_pct_tonne"])
                    cost += prod * (float(data["machines"][machine]["conversion_cost_per_tonne"]) + float(data["config"]["energy_mwh_per_tonne"]) * float(data["weeks"][week]["energy_price_usd_per_mwh"]))
                    cost += reject * float(data["weeks"][week]["landfill_cost_per_reject_tonne"])
                if prod_machine_week > float(data["machines"][machine]["weekly_capacity_tonnes"]) + tol:
                    errors.append(f"{sid},{week},{machine} exceeds weekly machine capacity")
                if chem > float(data["machines"][machine]["deinking_chemical_limit_kg"]) + tol:
                    errors.append(f"{sid},{week},{machine} exceeds deinking chemical capacity")
                if cod > float(data["machines"][machine]["effluent_cod_limit_kg"]) + tol:
                    errors.append(f"{sid},{week},{machine} exceeds effluent COD limit")
            for grade in data["grades"]:
                demand = data["base_demand"][week, grade] * data["demand_mult"][sid, week, grade]
                prod_grade = sum(production[sid, week, m, grade] for m in data["machines"])
                prev = data["initial"][grade] if week == 1 else inventory[sid, week - 1, grade]
                if abs(prev + prod_grade + shortfall[sid, week, grade] - demand - inventory[sid, week, grade]) > max(tol, 1e-5 * max(1.0, demand)):
                    errors.append(f"{sid},{week},{grade} inventory balance fails")
                if shortfall[sid, week, grade] > float(data["config"]["max_shortfall_fraction"]) * demand + tol:
                    errors.append(f"{sid},{week},{grade} exceeds shortfall cap")
                warehouse_used[week] += inventory[sid, week, grade]
                cost += inventory[sid, week, grade] * float(data["grades"][grade]["inventory_cost_per_tonne_week"])
                cost += shortfall[sid, week, grade] * float(data["grades"][grade]["shortfall_penalty_per_tonne"])
        for week in weeks:
            for source in data["sources"]:
                available = contract[week, source] + spot[sid, week, source]
                if source_used[week, source] > available + max(tol, 1e-5 * max(1.0, source_used[week, source])):
                    errors.append(f"{sid},{week},{source} consumes more fiber than procured")
                cost += spot[sid, week, source] * float(data["sources"][source]["contract_cost_per_tonne"]) * float(data["contracts"][week, source]["spot_cost_multiplier"])
            if warehouse_used[week] > float(data["weeks"][week]["warehouse_limit_tonnes"]) + tol:
                errors.append(f"{sid},{week} exceeds warehouse capacity")
        final_week = weeks[-1]
        for grade, gr in data["grades"].items():
            if inventory[sid, final_week, grade] + tol < float(gr["target_final_inventory_tonnes"]):
                errors.append(f"{sid},{grade} misses final inventory target")
        scenario_cost[sid] = cost

    expected = sum(probs[s] * scenario_cost[s] for s in scenario_cost)
    cvar = weighted_cvar(scenario_cost, probs, float(data["config"]["cvar_alpha"]))
    objective = expected + float(data["config"]["risk_weight"]) * cvar
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "expected_cost": expected,
        "cvar_cost": cvar,
        "fixed_contract_cost": fixed_contract_cost,
        "errors": errors[:250],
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

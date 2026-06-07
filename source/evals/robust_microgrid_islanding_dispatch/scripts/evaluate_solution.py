#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "robust_microgrid_islanding_dispatch"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-5


REQUIRED_COLUMNS = [
    "row_type",
    "scenario_id",
    "hour",
    "asset_id",
    "commit",
    "power_kw",
    "charge_kw",
    "discharge_kw",
    "soc_kwh",
    "curtail_kw",
    "shed_kw",
    "reserve_kw",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as fobj:
        return list(csv.DictReader(fobj))


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(float(row[key]))


def flag(row: dict[str, str], key: str) -> bool:
    return int(float(row[key])) == 1


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as fobj:
        config = json.load(fobj)
    time_periods = {i(row, "hour"): row for row in read_csv(data_dir / "time_periods.csv")}
    generators = {row["generator_id"]: row for row in read_csv(data_dir / "generators.csv")}
    storage = {row["storage_id"]: row for row in read_csv(data_dir / "storage_units.csv")}
    ev_clusters = {row["cluster_id"]: row for row in read_csv(data_dir / "ev_clusters.csv")}
    renewables = {i(row, "hour"): row for row in read_csv(data_dir / "renewable_forecast.csv")}
    grid_limits = {i(row, "hour"): row for row in read_csv(data_dir / "grid_limits.csv")}
    demand_response = {i(row, "hour"): row for row in read_csv(data_dir / "demand_response.csv")}
    scenarios = {row["scenario_id"]: row for row in read_csv(data_dir / "scenarios.csv")}
    scenario_hourly = {
        (row["scenario_id"], i(row, "hour")): row
        for row in read_csv(data_dir / "scenario_hourly.csv")
    }
    return {
        "config": config,
        "time_periods": time_periods,
        "generators": generators,
        "storage": storage,
        "ev_clusters": ev_clusters,
        "renewables": renewables,
        "grid_limits": grid_limits,
        "demand_response": demand_response,
        "scenarios": scenarios,
        "scenario_hourly": scenario_hourly,
    }


def hours(data: dict[str, Any]) -> list[int]:
    return sorted(data["time_periods"])


def connected(ev: dict[str, str], hour: int) -> bool:
    return i(ev, "arrival_hour") <= hour < i(ev, "departure_hour")


def renewable_available(data: dict[str, Any], scenario_id: str, hour: int, asset_id: str) -> float:
    hourly = data["scenario_hourly"][(scenario_id, hour)]
    forecast = data["renewables"][hour]
    if asset_id == "pv":
        return f(forecast, "pv_kw") * f(hourly, "pv_multiplier")
    if asset_id == "wind":
        return f(forecast, "wind_kw") * f(hourly, "wind_multiplier")
    raise KeyError(asset_id)


def cvar_tail(costs: list[tuple[float, float]], alpha: float) -> float:
    tail_mass = max(1.0 - alpha, EPS)
    ordered = sorted(costs, key=lambda item: item[0])
    cumulative = 0.0
    tail_total = 0.0
    remaining = tail_mass
    for cost, probability in ordered:
        next_cumulative = cumulative + probability
        if next_cumulative > alpha + EPS:
            mass = min(probability, next_cumulative - alpha, remaining)
            tail_total += mass * cost
            remaining -= mass
            if remaining <= EPS:
                break
        cumulative = next_cumulative
    return tail_total / tail_mass


def as_nonnegative(row: dict[str, str], key: str, line_no: int, errors: list[str]) -> float:
    text = (row.get(key) or "").strip()
    if text == "":
        return 0.0
    try:
        value = float(text)
    except Exception:
        errors.append(f"Line {line_no}: {key} must be numeric")
        return 0.0
    if value < -EPS:
        errors.append(f"Line {line_no}: {key} must be nonnegative")
    return max(0.0, value)


def parse_solution(solution_path: Path, data: dict[str, Any]) -> tuple[dict[tuple[str, str, int, str], dict[str, float]], list[str]]:
    errors: list[str] = []
    rows: dict[tuple[str, str, int, str], dict[str, float]] = {}
    allowed_row_types = {
        "generator",
        "storage",
        "ev_cluster",
        "grid",
        "renewable",
        "demand_response",
        "load_shed",
    }
    with solution_path.open(newline="") as fobj:
        reader = csv.DictReader(fobj)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return rows, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            if not any((row.get(col) or "").strip() for col in REQUIRED_COLUMNS):
                continue
            row_type = (row.get("row_type") or "").strip()
            scenario_id = (row.get("scenario_id") or "").strip()
            asset_id = (row.get("asset_id") or "").strip()
            hour_text = (row.get("hour") or "").strip()
            if row_type not in allowed_row_types:
                errors.append(f"Line {line_no}: unknown row_type {row_type}")
                continue
            if scenario_id not in data["scenarios"]:
                errors.append(f"Line {line_no}: unknown scenario_id {scenario_id}")
                continue
            try:
                hour = int(float(hour_text))
            except Exception:
                errors.append(f"Line {line_no}: hour must be an integer")
                continue
            if hour not in data["time_periods"]:
                errors.append(f"Line {line_no}: unknown hour {hour}")
                continue
            if row_type == "generator" and asset_id not in data["generators"]:
                errors.append(f"Line {line_no}: unknown generator {asset_id}")
            if row_type == "storage" and asset_id not in data["storage"]:
                errors.append(f"Line {line_no}: unknown storage unit {asset_id}")
            if row_type == "ev_cluster" and asset_id not in data["ev_clusters"]:
                errors.append(f"Line {line_no}: unknown EV cluster {asset_id}")
            if row_type == "grid" and asset_id != "grid":
                errors.append(f"Line {line_no}: grid row must use asset_id grid")
            if row_type == "renewable" and asset_id not in {"pv", "wind"}:
                errors.append(f"Line {line_no}: renewable asset must be pv or wind")
            if row_type == "demand_response" and asset_id != "flex_load":
                errors.append(f"Line {line_no}: demand_response row must use asset_id flex_load")
            if row_type == "load_shed" and asset_id != "critical_load":
                errors.append(f"Line {line_no}: load_shed row must use asset_id critical_load")
            key = (row_type, scenario_id, hour, asset_id)
            if key in rows:
                errors.append(f"Line {line_no}: duplicate row for {key}")
                continue
            commit_text = (row.get("commit") or "").strip()
            commit = 0.0
            if row_type == "generator":
                try:
                    commit = float(commit_text)
                except Exception:
                    errors.append(f"Line {line_no}: generator commit must be 0 or 1")
                if abs(commit - round(commit)) > EPS or round(commit) not in {0, 1}:
                    errors.append(f"Line {line_no}: generator commit must be 0 or 1")
                commit = float(round(commit))
            elif commit_text not in {"", "0", "0.0"}:
                errors.append(f"Line {line_no}: non-generator commit must be blank or 0")
            rows[key] = {
                "commit": commit,
                "power_kw": as_nonnegative(row, "power_kw", line_no, errors),
                "charge_kw": as_nonnegative(row, "charge_kw", line_no, errors),
                "discharge_kw": as_nonnegative(row, "discharge_kw", line_no, errors),
                "soc_kwh": as_nonnegative(row, "soc_kwh", line_no, errors),
                "curtail_kw": as_nonnegative(row, "curtail_kw", line_no, errors),
                "shed_kw": as_nonnegative(row, "shed_kw", line_no, errors),
                "reserve_kw": as_nonnegative(row, "reserve_kw", line_no, errors),
            }

    required: set[tuple[str, str, int, str]] = set()
    for scenario_id in data["scenarios"]:
        for hour in hours(data):
            required.update(("generator", scenario_id, hour, gid) for gid in data["generators"])
            required.update(("storage", scenario_id, hour, bid) for bid in data["storage"])
            required.update(("ev_cluster", scenario_id, hour, eid) for eid in data["ev_clusters"])
            required.add(("grid", scenario_id, hour, "grid"))
            required.add(("renewable", scenario_id, hour, "pv"))
            required.add(("renewable", scenario_id, hour, "wind"))
            required.add(("demand_response", scenario_id, hour, "flex_load"))
            required.add(("load_shed", scenario_id, hour, "critical_load"))
    missing = sorted(required - set(rows))
    extras = sorted(set(rows) - required)
    if missing:
        errors.append(f"Missing {len(missing)} required rows; first missing row is {missing[0]}")
    if extras:
        errors.append(f"Found {len(extras)} unexpected rows; first unexpected row is {extras[0]}")
    return rows, errors


def get(rows: dict[tuple[str, str, int, str], dict[str, float]], row_type: str, scenario_id: str, hour: int, asset_id: str, field: str) -> float:
    return rows[(row_type, scenario_id, hour, asset_id)][field]


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    rows, errors = parse_solution(solution_path, data)
    if errors:
        return {"feasible": False, "errors": errors[:200], "error_count": len(errors)}

    commit_by_asset_hour: dict[tuple[str, int], float] = {}
    for gid in data["generators"]:
        for hour in hours(data):
            scenario_values = [
                get(rows, "generator", scenario_id, hour, gid, "commit")
                for scenario_id in data["scenarios"]
            ]
            if max(scenario_values) - min(scenario_values) > EPS:
                errors.append(f"Generator commitment for {gid} hour {hour} differs across scenarios")
            commit_by_asset_hour[(gid, hour)] = scenario_values[0]

    for gid, gen in data["generators"].items():
        min_up = i(gen, "min_up_hours")
        min_down = i(gen, "min_down_hours")
        prior = int(config["initial_commitment"].get(gid, 0))
        commits = [int(round(commit_by_asset_hour[(gid, hour)])) for hour in hours(data)]
        padded = [prior] + commits
        for idx, value in enumerate(commits):
            prev = padded[idx]
            if value == 1 and prev == 0:
                window = commits[idx : min(idx + min_up, len(commits))]
                if any(v == 0 for v in window):
                    errors.append(f"{gid} startup at hour {idx} violates minimum up time {min_up}")
            if value == 0 and prev == 1:
                window = commits[idx : min(idx + min_down, len(commits))]
                if any(v == 1 for v in window):
                    errors.append(f"{gid} shutdown at hour {idx} violates minimum down time {min_down}")

    scenario_costs: dict[str, float] = {}
    scenario_diagnostics: dict[str, Any] = {}
    for scenario_id, scenario in data["scenarios"].items():
        scenario_cost = 0.0
        emissions = 0.0
        dr_daily = 0.0
        dr_consecutive = 0
        storage_prev = {bid: f(unit, "initial_soc_kwh") for bid, unit in data["storage"].items()}
        ev_prev = {eid: f(ev, "initial_soc_kwh") for eid, ev in data["ev_clusters"].items()}
        gen_prev_power = {gid: 0.0 for gid in data["generators"]}

        for hour in hours(data):
            hourly = data["scenario_hourly"][(scenario_id, hour)]
            period = data["time_periods"][hour]
            load = f(period, "base_load_kw") * f(hourly, "load_multiplier")
            rebound = 0.0
            for source_hour, dr_row in data["demand_response"].items():
                if i(dr_row, "rebound_hour") == hour:
                    rebound += get(rows, "demand_response", scenario_id, source_hour, "flex_load", "curtail_kw") * f(dr_row, "rebound_fraction")
            dr_curtail = get(rows, "demand_response", scenario_id, hour, "flex_load", "curtail_kw")
            dr_limit = f(data["demand_response"].get(hour, {"max_curtail_kw": "0"}), "max_curtail_kw")
            if dr_curtail > dr_limit + EPS:
                errors.append(f"{scenario_id} hour {hour}: demand response exceeds hourly limit")
            dr_daily += dr_curtail
            dr_consecutive = dr_consecutive + 1 if dr_curtail > EPS else 0
            if dr_consecutive > int(config["max_consecutive_dr_hours"]):
                errors.append(f"{scenario_id}: demand response used for too many consecutive hours ending at {hour}")
            shed = get(rows, "load_shed", scenario_id, hour, "critical_load", "shed_kw")
            if shed > f(hourly, "max_critical_shed_kw") + EPS:
                errors.append(f"{scenario_id} hour {hour}: critical load shed exceeds emergency cap")
            if shed > f(period, "critical_load_kw") * f(hourly, "load_multiplier") + EPS:
                errors.append(f"{scenario_id} hour {hour}: critical load shed exceeds critical load")

            supply = 0.0
            charge_load = 0.0
            reserve = 0.0
            sync_reserve = 0.0
            gridforming_storage_reserve = 0.0
            inertia_score = 0.0

            grid_import = get(rows, "grid", scenario_id, hour, "grid", "power_kw")
            grid_cap = f(data["grid_limits"][hour], "import_cap_kw") * f(hourly, "grid_import_multiplier")
            if flag(hourly, "islanded") and grid_import > EPS:
                errors.append(f"{scenario_id} hour {hour}: grid import must be zero during islanding")
            if grid_import > grid_cap + EPS:
                errors.append(f"{scenario_id} hour {hour}: grid import exceeds stressed grid cap")
            supply += grid_import
            scenario_cost += grid_import * f(period, "tariff_import_per_kwh")

            for asset_id in ("pv", "wind"):
                used = get(rows, "renewable", scenario_id, hour, asset_id, "power_kw")
                curtail = get(rows, "renewable", scenario_id, hour, asset_id, "curtail_kw")
                available = renewable_available(data, scenario_id, hour, asset_id)
                if abs(used + curtail - available) > 1e-3:
                    errors.append(f"{scenario_id} hour {hour}: {asset_id} used plus curtailment must equal availability")
                supply += used
                scenario_cost += curtail * float(config["renewable_curtailment_cost_per_kwh"])

            for gid, gen in data["generators"].items():
                commit = commit_by_asset_hour[(gid, hour)]
                power = get(rows, "generator", scenario_id, hour, gid, "power_kw")
                gen_reserve = get(rows, "generator", scenario_id, hour, gid, "reserve_kw")
                if power > f(gen, "max_kw") * commit + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {gid} output exceeds committed maximum")
                if power + EPS < f(gen, "min_kw") * commit:
                    errors.append(f"{scenario_id} hour {hour}: {gid} output is below committed minimum")
                if gen_reserve > f(gen, "max_kw") * commit - power + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {gid} reserve exceeds headroom")
                if gen_reserve > f(gen, "ramp_up_kw") + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {gid} reserve exceeds ramp-up capability")
                if hour > min(hours(data)):
                    if power - gen_prev_power[gid] > f(gen, "ramp_up_kw") + f(gen, "max_kw") * (1.0 - commit_by_asset_hour[(gid, hour - 1)]) + EPS:
                        errors.append(f"{scenario_id} hour {hour}: {gid} ramps up too quickly")
                    if gen_prev_power[gid] - power > f(gen, "ramp_down_kw") + f(gen, "max_kw") * (1.0 - commit) + EPS:
                        errors.append(f"{scenario_id} hour {hour}: {gid} ramps down too quickly")
                prior_commit = int(config["initial_commitment"].get(gid, 0)) if hour == min(hours(data)) else int(round(commit_by_asset_hour[(gid, hour - 1)]))
                startup = 1 if int(round(commit)) == 1 and prior_commit == 0 else 0
                supply += power
                reserve += gen_reserve
                sync_reserve += gen_reserve
                inertia_score += commit * f(gen, "inertia_score")
                emissions += power * f(gen, "emission_kg_per_kwh")
                scenario_cost += power * f(gen, "marginal_cost_per_kwh")
                scenario_cost += commit * f(gen, "no_load_cost_per_hour")
                scenario_cost += startup * f(gen, "startup_cost")
                gen_prev_power[gid] = power

            for bid, unit in data["storage"].items():
                charge = get(rows, "storage", scenario_id, hour, bid, "charge_kw")
                discharge = get(rows, "storage", scenario_id, hour, bid, "discharge_kw")
                soc = get(rows, "storage", scenario_id, hour, bid, "soc_kwh")
                unit_reserve = get(rows, "storage", scenario_id, hour, bid, "reserve_kw")
                if charge > f(unit, "max_charge_kw") + EPS or discharge > f(unit, "max_discharge_kw") + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {bid} exceeds charge/discharge power limit")
                if charge > EPS and discharge > EPS:
                    errors.append(f"{scenario_id} hour {hour}: {bid} charges and discharges simultaneously")
                expected_soc = storage_prev[bid] + charge * f(unit, "charge_efficiency") - discharge / f(unit, "discharge_efficiency")
                if abs(soc - expected_soc) > 1e-3:
                    errors.append(f"{scenario_id} hour {hour}: {bid} SOC recursion mismatch")
                if soc < f(unit, "min_soc_kwh") - EPS or soc > f(unit, "max_soc_kwh") + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {bid} SOC out of bounds")
                if unit_reserve > max(0.0, f(unit, "max_discharge_kw") - discharge) + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {bid} reserve exceeds discharge headroom")
                supply += discharge
                charge_load += charge
                reserve += unit_reserve
                if flag(unit, "grid_forming"):
                    gridforming_storage_reserve += unit_reserve
                    inertia_score += (soc / 100.0) * f(unit, "inertia_score_per_100kwh")
                scenario_cost += (charge + discharge) * 0.5 * f(unit, "cycle_cost_per_kwh")
                storage_prev[bid] = soc

            for eid, ev in data["ev_clusters"].items():
                charge = get(rows, "ev_cluster", scenario_id, hour, eid, "charge_kw")
                discharge = get(rows, "ev_cluster", scenario_id, hour, eid, "discharge_kw")
                soc = get(rows, "ev_cluster", scenario_id, hour, eid, "soc_kwh")
                ev_reserve = get(rows, "ev_cluster", scenario_id, hour, eid, "reserve_kw")
                multiplier = f(hourly, "ev_availability_multiplier")
                if not connected(ev, hour):
                    if charge > EPS or discharge > EPS or ev_reserve > EPS:
                        errors.append(f"{scenario_id} hour {hour}: {eid} exchanges power while disconnected")
                    expected_soc = ev_prev[eid]
                else:
                    if charge > f(ev, "max_charge_kw") * multiplier + EPS or discharge > f(ev, "max_discharge_kw") * multiplier + EPS:
                        errors.append(f"{scenario_id} hour {hour}: {eid} exceeds derated EV power limit")
                    if not flag(ev, "v2g_allowed") and discharge > EPS:
                        errors.append(f"{scenario_id} hour {hour}: {eid} discharges without V2G permission")
                    if charge > EPS and discharge > EPS:
                        errors.append(f"{scenario_id} hour {hour}: {eid} charges and discharges simultaneously")
                    expected_soc = ev_prev[eid] + charge * f(ev, "charge_efficiency") - discharge / f(ev, "discharge_efficiency")
                if abs(soc - expected_soc) > 1e-3:
                    errors.append(f"{scenario_id} hour {hour}: {eid} SOC recursion mismatch")
                if soc < f(ev, "min_soc_kwh") - EPS or soc > f(ev, "max_soc_kwh") + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {eid} SOC out of bounds")
                if connected(ev, hour) and ev_reserve > max(0.0, f(ev, "max_discharge_kw") * multiplier - discharge) + EPS:
                    errors.append(f"{scenario_id} hour {hour}: {eid} reserve exceeds derated discharge headroom")
                if hour == i(ev, "departure_hour") - 1 and soc < f(ev, "target_soc_kwh") - EPS:
                    errors.append(f"{scenario_id}: {eid} misses departure energy target")
                supply += discharge
                charge_load += charge
                reserve += ev_reserve
                scenario_cost += (charge + discharge) * 0.5 * f(ev, "cycle_cost_per_kwh")
                ev_prev[eid] = soc

            if reserve + EPS < f(hourly, "reserve_requirement_kw"):
                errors.append(f"{scenario_id} hour {hour}: upward reserve requirement is not met")
            if flag(hourly, "islanded"):
                if sync_reserve + EPS < float(config["island_min_synchronous_reserve_kw"]):
                    errors.append(f"{scenario_id} hour {hour}: islanded synchronous reserve is too low")
                if gridforming_storage_reserve + EPS < float(config["grid_forming_storage_reserve_fraction"]) * f(hourly, "reserve_requirement_kw"):
                    errors.append(f"{scenario_id} hour {hour}: grid-forming storage reserve is too low")
                if inertia_score + EPS < float(config["island_min_inertia_score"]):
                    errors.append(f"{scenario_id} hour {hour}: islanding inertia score is too low")

            demand_after_flex = load + rebound - dr_curtail - shed
            if demand_after_flex < -EPS:
                errors.append(f"{scenario_id} hour {hour}: curtailment plus shedding exceeds scenario load")
            if abs(supply - (demand_after_flex + charge_load)) > 1e-3:
                errors.append(f"{scenario_id} hour {hour}: power balance mismatch")

            scenario_cost += dr_curtail * f(data["demand_response"].get(hour, {"discomfort_cost_per_kwh": "0"}), "discomfort_cost_per_kwh")
            scenario_cost += shed * float(config["load_shed_penalty_per_kwh"])

        for bid, unit in data["storage"].items():
            if storage_prev[bid] + EPS < f(unit, "initial_soc_kwh"):
                errors.append(f"{scenario_id}: {bid} ends below initial SOC")
        if dr_daily > float(config["max_daily_dr_kwh"]) + EPS:
            errors.append(f"{scenario_id}: daily demand response exceeds limit")
        if emissions > float(config["scenario_emissions_cap_kg"]) + EPS:
            errors.append(f"{scenario_id}: emissions exceed scenario cap")
        scenario_costs[scenario_id] = scenario_cost
        scenario_diagnostics[scenario_id] = {
            "cost": scenario_cost,
            "emissions_kg": emissions,
            "daily_demand_response_kwh": dr_daily,
        }

    probabilities = {sid: f(row, "probability") for sid, row in data["scenarios"].items()}
    expected_cost = sum(probabilities[sid] * scenario_costs[sid] for sid in scenario_costs)
    tail_cost = cvar_tail([(scenario_costs[sid], probabilities[sid]) for sid in scenario_costs], float(config["tail_risk_alpha"]))
    objective = expected_cost + float(config["tail_risk_weight"]) * tail_cost

    return {
        "feasible": not errors,
        "errors": errors[:200],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "expected_cost": expected_cost,
        "tail_cost": tail_cost,
        "scenario_costs": scenario_costs,
        "scenario_diagnostics": scenario_diagnostics,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate robust microgrid dispatch solution.")
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(validate_and_score(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

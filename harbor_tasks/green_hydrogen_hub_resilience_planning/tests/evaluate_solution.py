#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "green_hydrogen_hub_resilience_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def coerce_row(row: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        text = "" if value is None else value.strip()
        if text == "":
            result[key] = text
            continue
        try:
            result[key] = int(text) if "." not in text and "e" not in text.lower() else float(text)
        except ValueError:
            result[key] = text
    return result


def num(value: Any, default: float | None = None) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        if default is not None:
            return default
        raise
    if not math.isfinite(out):
        if default is not None:
            return default
        raise ValueError(f"non-finite numeric value {value!r}")
    return out


def as_int(value: Any, label: str, errors: list[str], minimum: int = 0) -> int:
    try:
        out = int(value)
    except (TypeError, ValueError):
        errors.append(f"{label} must be an integer, got {value!r}.")
        return minimum
    if abs(num(value, out) - out) > 1e-7:
        errors.append(f"{label} must be a whole number, got {value!r}.")
    if out < minimum:
        errors.append(f"{label} must be at least {minimum}, got {out}.")
    return out


def truthy(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "open", "active"}
    return False


def load_data(env_dir: Path) -> dict[str, Any]:
    data_dir = env_dir / "data"
    sites = {row["site_id"]: coerce_row(row) for row in read_csv(data_dir / "sites.csv")}
    customers = {row["customer_id"]: coerce_row(row) for row in read_csv(data_dir / "customers.csv")}
    lanes = {row["lane_id"]: coerce_row(row) for row in read_csv(data_dir / "lanes.csv")}
    scenarios = {row["scenario_id"]: coerce_row(row) for row in read_csv(data_dir / "scenarios.csv")}
    forecast = {
        (int(row["hour"]), row["site_id"]): coerce_row(row)
        for row in read_csv(data_dir / "hourly_forecast.csv")
    }
    site_hourly = {
        (row["scenario_id"], int(row["hour"]), row["site_id"]): coerce_row(row)
        for row in read_csv(data_dir / "scenario_site_hourly.csv")
    }
    demand = {
        (row["scenario_id"], int(row["hour"]), row["customer_id"]): coerce_row(row)
        for row in read_csv(data_dir / "scenario_customer_hourly_demand.csv")
    }
    lane_hourly = {
        (row["scenario_id"], int(row["hour"]), row["lane_id"]): coerce_row(row)
        for row in read_csv(data_dir / "scenario_lane_hourly.csv")
    }
    return {
        "config": json.loads((data_dir / "config.json").read_text(encoding="utf-8")),
        "sites": sites,
        "customers": customers,
        "lanes": lanes,
        "scenarios": scenarios,
        "forecast": forecast,
        "site_hourly": site_hourly,
        "demand": demand,
        "lane_hourly": lane_hourly,
    }


def hours(data: dict[str, Any]) -> list[int]:
    return list(range(int(data["config"]["planning_horizon_hours"])))


def parse_solution(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict):
        return None, ["Top-level solution must be a JSON object."]
    return payload, []


def unique_rows(rows: Any, keys: tuple[str, ...], label: str, errors: list[str]) -> dict[tuple[Any, ...], dict[str, Any]]:
    if not isinstance(rows, list):
        errors.append(f"{label} must be a list.")
        return {}
    result: dict[tuple[Any, ...], dict[str, Any]] = {}
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"{label}[{index}] must be an object.")
            continue
        key = tuple(row.get(part) for part in keys)
        if any(value in (None, "") for value in key):
            errors.append(f"{label}[{index}] missing one of {keys}.")
            continue
        if key in result:
            errors.append(f"Duplicate {label} row for key {key}.")
            continue
        result[key] = row
    return result


def weighted_cvar(values: dict[str, float], scenarios: dict[str, dict[str, Any]], alpha: float) -> float:
    tail_mass = max(1.0 - alpha, 1e-9)
    ordered = sorted(values.items(), key=lambda item: item[1], reverse=True)
    remaining = tail_mass
    total = 0.0
    for sid, cost in ordered:
        if remaining <= 1e-12:
            break
        prob = num(scenarios[sid]["probability"])
        take = min(prob, remaining)
        total += take * cost
        remaining -= take
    return total / tail_mass


def result_payload(errors: list[str], diagnostics: dict[str, Any] | None = None) -> dict[str, Any]:
    payload = {
        "feasible": not errors,
        "errors": errors[:80],
        "error_count": len(errors),
    }
    if diagnostics:
        payload.update(diagnostics)
    return payload


def evaluate(solution_path: Path, env_dir: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    cfg = data["config"]
    tol = float(cfg.get("numerical_tolerance", 1e-4))
    hrs = hours(data)
    sites = data["sites"]
    customers = data["customers"]
    lanes = data["lanes"]
    scenarios = data["scenarios"]
    errors: list[str] = []

    payload, parse_errors = parse_solution(solution_path)
    errors.extend(parse_errors)
    if payload is None:
        return result_payload(errors)

    infra_rows = unique_rows(payload.get("infrastructure"), ("site_id",), "infrastructure", errors)
    op_rows = unique_rows(payload.get("operations"), ("scenario_id", "hour", "site_id"), "operations", errors)
    delivery_rows = unique_rows(payload.get("deliveries"), ("scenario_id", "hour", "lane_id"), "deliveries", errors)
    short_rows = unique_rows(payload.get("shortfalls"), ("scenario_id", "hour", "customer_id"), "shortfalls", errors)

    for site_id in sorted(set(sites) - {key[0] for key in infra_rows}):
        errors.append(f"Missing infrastructure row for site {site_id}.")
    infra: dict[str, dict[str, Any]] = {}
    first_stage_cost = 0.0
    for (site_id,), row in infra_rows.items():
        if site_id not in sites:
            errors.append(f"Unknown site_id {site_id}.")
            continue
        site = sites[site_id]
        modules = as_int(row.get("electrolyzer_modules"), f"electrolyzer_modules for {site_id}", errors)
        tanks = as_int(row.get("tank_modules"), f"tank_modules for {site_id}", errors)
        polishing = truthy(row.get("polishing_active"))
        active = truthy(row.get("active"))
        if modules > int(site["max_modules"]):
            errors.append(f"{site_id} uses {modules} electrolyzer modules above max {site['max_modules']}.")
        if tanks > int(site["max_tank_modules"]):
            errors.append(f"{site_id} uses {tanks} tank modules above max {site['max_tank_modules']}.")
        if (modules > 0 or tanks > 0 or polishing) and not active:
            errors.append(f"{site_id} has selected equipment but active is false.")
        capacity = num(site["tank_base_kg"]) + tanks * num(site["tank_module_capacity_kg"])
        infra[site_id] = {
            "active": active,
            "modules": modules,
            "tanks": tanks,
            "polishing": polishing,
            "capacity": capacity,
        }
        first_stage_cost += modules * num(site["module_daily_cost"])
        first_stage_cost += tanks * num(site["tank_daily_cost"])
        if polishing:
            first_stage_cost += num(site["polishing_daily_cost"])

    for sid in scenarios:
        for hour in hrs:
            for site_id in sites:
                if (sid, hour, site_id) not in op_rows:
                    errors.append(f"Missing operations row for {(sid, hour, site_id)}.")
            for customer_id in customers:
                if (sid, hour, customer_id) not in short_rows:
                    errors.append(f"Missing shortfall row for {(sid, hour, customer_id)}.")

    deliveries_by_shc: dict[tuple[str, int, str], float] = defaultdict(float)
    deliveries_by_shs: dict[tuple[str, int, str], float] = defaultdict(float)
    high_purity_by_shs: dict[tuple[str, int, str], float] = defaultdict(float)
    driver_hours: dict[tuple[str, int], float] = defaultdict(float)
    scenario_costs: dict[str, float] = defaultdict(float)

    for (sid, hour, lane_id), row in delivery_rows.items():
        if sid not in scenarios:
            errors.append(f"Unknown delivery scenario_id {sid}.")
            continue
        if not isinstance(hour, int) or hour not in hrs:
            errors.append(f"Invalid delivery hour {hour}.")
            continue
        if lane_id not in lanes:
            errors.append(f"Unknown lane_id {lane_id}.")
            continue
        lane = lanes[lane_id]
        impact = data["lane_hourly"][(sid, hour, lane_id)]
        kg = num(row.get("kg"), 0.0)
        trips = as_int(row.get("trips"), f"trips for {(sid, hour, lane_id)}", errors)
        if kg < -tol:
            errors.append(f"Negative delivery kg for {(sid, hour, lane_id)}.")
        if trips < -tol:
            errors.append(f"Negative trip count for {(sid, hour, lane_id)}.")
        if kg > trips * num(lane["kg_per_trip"]) + tol:
            errors.append(f"Delivery on {lane_id} at {(sid, hour)} exceeds payload of submitted trips.")
        if truthy(impact["closed"]) and (kg > tol or trips > 0):
            errors.append(f"Delivery uses closed lane {lane_id} at {(sid, hour)}.")
        if trips > int(impact["max_trips"]):
            errors.append(f"Delivery on {lane_id} at {(sid, hour)} uses {trips} trips above cap {impact['max_trips']}.")
        if not (int(lane["hazmat_window_start"]) <= hour <= int(lane["hazmat_window_end"])) and (kg > tol or trips > 0):
            errors.append(f"Delivery on {lane_id} at hour {hour} violates hazmat window.")
        customer_id = str(lane["customer_id"])
        site_id = str(lane["origin_site"])
        deliveries_by_shc[(sid, hour, customer_id)] += kg
        deliveries_by_shs[(sid, hour, site_id)] += kg
        if num(customers[customer_id]["purity_required_pct"]) >= 99.99:
            high_purity_by_shs[(sid, hour, site_id)] += kg
        driver_hours[(sid, hour)] += trips * num(lane["driver_hours_per_trip"]) * num(impact["travel_time_multiplier"])
        scenario_costs[sid] += trips * num(lane["cost_per_trip"]) * num(impact["travel_time_multiplier"])

    for (sid, hour), used in driver_hours.items():
        if used > num(scenarios[sid]["driver_hours_cap"]) + tol:
            errors.append(f"Driver hours at {(sid, hour)} are {used:.3f}, above cap {scenarios[sid]['driver_hours_cap']}.")

    shortfall_by_sc: dict[tuple[str, str], float] = defaultdict(float)
    demand_by_sc: dict[tuple[str, str], float] = defaultdict(float)
    critical_streak: dict[tuple[str, str], int] = defaultdict(int)
    storage_end: dict[tuple[str, int, str], float] = {}
    emissions: dict[str, float] = defaultdict(float)
    water_used: dict[tuple[str, str], float] = defaultdict(float)
    startup_used: dict[tuple[str, str], float] = defaultdict(float)

    for sid in scenarios:
        for hour in hrs:
            for customer_id, customer in customers.items():
                demand = num(data["demand"][(sid, hour, customer_id)]["demand_kg"])
                delivered = deliveries_by_shc[(sid, hour, customer_id)]
                row = short_rows.get((sid, hour, customer_id), {})
                short = num(row.get("kg"), 0.0)
                if short < -tol:
                    errors.append(f"Negative shortfall for {(sid, hour, customer_id)}.")
                if abs(delivered + short - demand) > max(0.05, tol * max(1.0, demand)):
                    errors.append(
                        f"Demand balance mismatch for {(sid, hour, customer_id)}: "
                        f"delivered {delivered:.3f} + shortfall {short:.3f} != demand {demand:.3f}."
                    )
                if short > num(customer["max_hourly_shortfall_fraction"]) * demand + 0.05:
                    errors.append(f"Hourly shortfall cap exceeded for {(sid, hour, customer_id)}.")
                key = (sid, customer_id)
                demand_by_sc[key] += demand
                shortfall_by_sc[key] += short
                scenario_costs[sid] += short * num(customer["shortfall_cost_per_kg"]) * num(customer["priority_weight"])
                if str(customer["segment"]) == "critical" and short > 0.01:
                    critical_streak[key] += 1
                    if critical_streak[key] > 2:
                        errors.append(f"Critical customer {customer_id} has more than two consecutive shortfall hours in {sid}.")
                else:
                    critical_streak[key] = 0

            total_inventory = 0.0
            for site_id, site in sites.items():
                row = op_rows.get((sid, hour, site_id), {})
                if not row:
                    continue
                selected = infra.get(site_id, {"modules": 0, "capacity": 0.0, "polishing": False})
                online = as_int(row.get("online_modules"), f"online_modules for {(sid, hour, site_id)}", errors)
                startup = as_int(row.get("startup_modules"), f"startup_modules for {(sid, hour, site_id)}", errors)
                production = num(row.get("production_kg"), 0.0)
                renewable = num(row.get("renewable_mwh"), 0.0)
                grid = num(row.get("grid_mwh"), 0.0)
                inventory = num(row.get("storage_end_kg"), 0.0)
                vent = num(row.get("vent_kg"), 0.0)
                water = num(row.get("water_m3"), 0.0)
                polishing = num(row.get("polishing_kg"), 0.0)
                if min(production, renewable, grid, inventory, vent, water, polishing) < -tol:
                    errors.append(f"Negative physical value in operations row {(sid, hour, site_id)}.")
                if online > selected["modules"]:
                    errors.append(f"Online modules above selected modules for {(sid, hour, site_id)}.")
                site_hour = data["site_hourly"][(sid, hour, site_id)]
                max_prod = online * num(site["module_capacity_kgph"]) * num(site_hour["module_capacity_multiplier"])
                min_prod = online * num(site["module_capacity_kgph"]) * num(site_hour["module_capacity_multiplier"]) * num(site["min_load_fraction"])
                if production > max_prod + 0.05:
                    errors.append(f"Production above module capacity for {(sid, hour, site_id)}.")
                if online > 0 and production + 0.05 < min_prod:
                    errors.append(f"Production below minimum load for {(sid, hour, site_id)}.")
                prev_online = 0 if hour == 0 else as_int(op_rows[(sid, hour - 1, site_id)].get("online_modules"), "previous online", errors)
                if startup + tol < max(0, online - prev_online):
                    errors.append(f"Startup modules understate online increase for {(sid, hour, site_id)}.")
                startup_used[(sid, site_id)] += startup
                required_energy = production * num(cfg["energy_mwh_per_kg_h2"]) + polishing * num(cfg["polishing_mwh_per_kg"])
                if abs(renewable + grid - required_energy) > max(0.05, tol * max(1.0, required_energy)):
                    errors.append(f"Energy balance mismatch for {(sid, hour, site_id)}.")
                available_renewable = num(data["forecast"][(hour, site_id)]["renewable_mwh"]) * num(site_hour["renewable_multiplier"])
                if renewable > available_renewable + 0.05:
                    errors.append(f"Renewable use above availability for {(sid, hour, site_id)}.")
                if grid > num(site_hour["grid_cap_mwh"]) + 0.05:
                    errors.append(f"Grid use above cap for {(sid, hour, site_id)}.")
                expected_water = production * num(cfg["water_m3_per_kg_h2"])
                if abs(water - expected_water) > max(0.05, tol * max(1.0, expected_water)):
                    errors.append(f"Water use mismatch for {(sid, hour, site_id)}.")
                if polishing > production + 0.05:
                    errors.append(f"Polishing above production for {(sid, hour, site_id)}.")
                if polishing + 0.05 < high_purity_by_shs[(sid, hour, site_id)]:
                    errors.append(f"High-purity deliveries exceed polished hydrogen for {(sid, hour, site_id)}.")
                if polishing > 0.05 and not selected["polishing"]:
                    errors.append(f"{site_id} polishes hydrogen without active polishing capability in {sid} hour {hour}.")
                previous = num(site["initial_inventory_kg"]) if hour == 0 else storage_end[(sid, hour - 1, site_id)]
                expected_inventory = previous + production - deliveries_by_shs[(sid, hour, site_id)] - vent
                if abs(inventory - expected_inventory) > max(0.05, tol * max(1.0, abs(expected_inventory))):
                    errors.append(f"Storage recursion mismatch for {(sid, hour, site_id)}.")
                if inventory > selected["capacity"] + 0.05:
                    errors.append(f"Storage above selected capacity for {(sid, hour, site_id)}.")
                if inventory < -0.05:
                    errors.append(f"Negative storage inventory for {(sid, hour, site_id)}.")
                storage_end[(sid, hour, site_id)] = inventory
                total_inventory += inventory
                water_used[(sid, site_id)] += water
                emissions[sid] += grid * num(data["forecast"][(hour, site_id)]["grid_emission_kg_per_mwh"])
                scenario_costs[sid] += production * num(site["variable_cost_per_kg"])
                scenario_costs[sid] += grid * num(data["forecast"][(hour, site_id)]["grid_price_per_mwh"]) * num(scenarios[sid]["grid_price_multiplier"])
                scenario_costs[sid] += water * num(cfg["water_cost_per_m3"])
                scenario_costs[sid] += startup * num(cfg["startup_cost_per_module"])
                scenario_costs[sid] += vent * num(cfg["vent_penalty_per_kg"])
                scenario_costs[sid] += polishing * num(site["polishing_cost_per_kg"])
            if total_inventory + 0.05 < num(cfg["system_min_reserve_kg"]):
                errors.append(f"System reserve below minimum at {(sid, hour)}.")

    for sid in scenarios:
        for customer_id, customer in customers.items():
            demand = demand_by_sc[(sid, customer_id)]
            short = shortfall_by_sc[(sid, customer_id)]
            delivered_fraction = 1.0 if demand <= tol else 1.0 - short / demand
            if delivered_fraction + 1e-6 < num(customer["service_floor_fraction"]):
                errors.append(f"Service floor missed for {(sid, customer_id)}: {delivered_fraction:.4f}.")
        if emissions[sid] > num(scenarios[sid]["emission_cap_kg"]) + 0.05:
            errors.append(f"Scenario {sid} emissions {emissions[sid]:.3f} exceed cap {scenarios[sid]['emission_cap_kg']}.")
        scenario_costs[sid] += emissions[sid] * num(cfg["emission_cost_per_kg"])
        for site_id, site in sites.items():
            limit = num(site["water_limit_m3_per_day"]) * max(
                num(data["site_hourly"][(sid, hour, site_id)]["water_limit_multiplier"]) for hour in hrs
            )
            if water_used[(sid, site_id)] > limit + 0.05:
                errors.append(f"Water permit exceeded for {(sid, site_id)}.")
            if startup_used[(sid, site_id)] > num(site["startup_limit"]) + 0.05:
                errors.append(f"Startup limit exceeded for {(sid, site_id)}.")
            final_inventory = storage_end.get((sid, hrs[-1], site_id), 0.0)
            if final_inventory + 0.05 < num(site["final_min_inventory_kg"]):
                errors.append(f"Final inventory below requirement for {(sid, site_id)}.")

    expected_cost = sum(num(scenarios[sid]["probability"]) * scenario_costs[sid] for sid in scenarios)
    cvar = weighted_cvar(scenario_costs, scenarios, num(cfg["tail_risk_alpha"]))
    objective = first_stage_cost + expected_cost + num(cfg["tail_risk_weight"]) * cvar
    diagnostics = {
        "objective": objective,
        "total_cost": objective,
        "first_stage_cost": first_stage_cost,
        "expected_operating_cost": expected_cost,
        "tail_cvar_cost": cvar,
        "scenario_costs": {sid: scenario_costs[sid] for sid in sorted(scenarios)},
        "emissions_kg": {sid: emissions[sid] for sid in sorted(scenarios)},
    }
    return result_payload(errors, diagnostics)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

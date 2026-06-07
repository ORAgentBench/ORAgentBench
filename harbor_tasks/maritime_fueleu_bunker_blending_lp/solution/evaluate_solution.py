#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "maritime_fueleu_bunker_blending_lp"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["row_type", "scenario_id", "month", "port_id", "voyage_id", "fuel_id", "value"]
PILOT_FUELS = {"MGO", "BIO_MGO"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def fnum(row: dict[str, str], key: str) -> float:
    return float(row[key])


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    ports = {r["port_id"]: r for r in read_csv(data_dir / "ports.csv")}
    fuels = {r["fuel_id"]: r for r in read_csv(data_dir / "fuels.csv")}
    classes = {r["vessel_class"]: r for r in read_csv(data_dir / "vessel_classes.csv")}
    route_rules = {r["route_id"]: r for r in read_csv(data_dir / "route_rules.csv")}
    voyages = {r["voyage_id"]: r for r in read_csv(data_dir / "voyages.csv")}
    elig = {(r["vessel_class"], r["fuel_id"]): float(r["max_energy_share"]) for r in read_csv(data_dir / "fuel_eligibility.csv")}
    contract = {(int(r["month"]), r["port_id"], r["fuel_id"]): r for r in read_csv(data_dir / "contract_limits.csv")}
    scenarios = {r["scenario_id"]: r for r in read_csv(data_dir / "scenarios.csv")}
    price_mult = {(r["scenario_id"], r["fuel_id"]): float(r["spot_price_multiplier"]) for r in read_csv(data_dir / "scenario_fuel_prices.csv")}
    spot = {(r["scenario_id"], int(r["month"]), r["port_id"], r["fuel_id"]): r for r in read_csv(data_dir / "spot_supply.csv")}
    cfg = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    return {
        "ports": ports,
        "fuels": fuels,
        "classes": classes,
        "routes": route_rules,
        "voyages": voyages,
        "elig": elig,
        "contract": contract,
        "scenarios": scenarios,
        "price_mult": price_mult,
        "spot": spot,
        "config": cfg,
    }


def weighted_cvar(values: dict[str, float], probs: dict[str, float], alpha: float) -> float:
    if not values:
        return 0.0
    best = None
    for z in values.values():
        score = z + sum(probs[s] * max(values[s] - z, 0.0) for s in values) / max(1e-12, 1.0 - alpha)
        if best is None or score < best:
            best = score
    return float(best)


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    tol = float(data["config"]["feasibility_tolerance"])
    errors: list[str] = []
    contract = defaultdict(float)
    spot = defaultdict(float)
    burn = defaultdict(float)
    shore = defaultdict(float)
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
            month_raw = row["month"].strip()
            port = row["port_id"].strip()
            vid = row["voyage_id"].strip()
            fuel = row["fuel_id"].strip()
            try:
                value = float(row["value"])
            except ValueError:
                errors.append(f"Line {line}: value is not numeric")
                continue
            if not math.isfinite(value) or value < -tol:
                errors.append(f"Line {line}: value must be finite and nonnegative")
                continue
            try:
                month = int(month_raw)
            except ValueError:
                errors.append(f"Line {line}: month must be an integer")
                continue
            key = (row_type, sid, month, port, vid, fuel)
            if key in seen:
                errors.append(f"Line {line}: duplicate decision key {key}")
                continue
            seen.add(key)
            if row_type == "contract":
                if sid or vid:
                    errors.append(f"Line {line}: contract rows must leave scenario_id and voyage_id blank")
                    continue
                if (month, port, fuel) not in data["contract"]:
                    errors.append(f"Line {line}: unknown contract month/port/fuel")
                    continue
                contract[month, port, fuel] += value
            elif row_type == "spot":
                if vid or sid not in data["scenarios"] or (sid, month, port, fuel) not in data["spot"]:
                    errors.append(f"Line {line}: invalid spot row")
                    continue
                spot[sid, month, port, fuel] += value
            elif row_type == "burn":
                if sid not in data["scenarios"] or vid not in data["voyages"] or fuel not in data["fuels"]:
                    errors.append(f"Line {line}: invalid burn row")
                    continue
                voyage = data["voyages"][vid]
                if int(voyage["month"]) != month or voyage["departure_port"] != port:
                    errors.append(f"Line {line}: burn row month/port does not match voyage")
                    continue
                burn[sid, vid, fuel] += value
            elif row_type == "shore_power":
                if fuel or sid not in data["scenarios"] or vid not in data["voyages"] or port not in data["ports"]:
                    errors.append(f"Line {line}: invalid shore_power row")
                    continue
                voyage = data["voyages"][vid]
                if int(voyage["month"]) != month or voyage["departure_port"] != port:
                    errors.append(f"Line {line}: shore_power row month/port does not match voyage")
                    continue
                shore[sid, vid] += value
            else:
                errors.append(f"Line {line}: unknown row_type {row_type}")

    for key, rule in data["contract"].items():
        val = contract[key]
        if val + tol < fnum(rule, "min_contract_tonnes"):
            errors.append(f"Contract {key} below required minimum lift")
        if val > fnum(rule, "max_contract_tonnes") + tol:
            errors.append(f"Contract {key} exceeds maximum lift")
    for key, rule in data["spot"].items():
        val = spot[key]
        if val > fnum(rule, "spot_capacity_tonnes") + tol:
            errors.append(f"Spot purchase {key} exceeds scenario supply")

    probs = {s: fnum(row, "probability") for s, row in data["scenarios"].items()}
    scenario_cost: dict[str, float] = {}
    scenario_ghg: dict[str, float] = {}
    scenario_energy: dict[str, float] = {}
    scenario_renewable: dict[str, float] = {}
    fixed_contract_cost = sum(
        tonnes * fnum(data["fuels"][fuel], "contract_price_usd_per_tonne")
        for (month, port, fuel), tonnes in contract.items()
    )
    for sid, srow in data["scenarios"].items():
        supply_used = defaultdict(float)
        ops_used = defaultdict(float)
        route_energy = defaultdict(float)
        route_renew = defaultdict(float)
        fuel_cost = fixed_contract_cost
        carbon_cost = 0.0
        shore_cost = 0.0
        total_ghg = 0.0
        total_energy = 0.0
        renewable_energy = 0.0
        for vid, voyage in data["voyages"].items():
            month = int(voyage["month"])
            port = voyage["departure_port"]
            cls = voyage["vessel_class"]
            route = voyage["route_id"]
            sea = fnum(voyage, "sea_energy_mwh")
            berth = fnum(voyage, "berth_energy_mwh")
            shore_val = shore[sid, vid]
            if shore_val > berth + tol:
                errors.append(f"{sid},{vid} uses more shore power than berth demand")
            if shore_val + tol < fnum(voyage, "min_ops_share") * berth:
                errors.append(f"{sid},{vid} misses required shore-power share")
            if shore_val > tol and int(data["ports"][port]["ops_available"]) == 0:
                errors.append(f"{sid},{vid} uses shore power at a port without OPS")
            required_burn = sea + berth - shore_val
            burn_total = sum(burn[sid, vid, f] for f in data["fuels"])
            if abs(burn_total - required_burn) > max(tol, 1e-5 * max(1.0, required_burn)):
                errors.append(f"{sid},{vid} does not balance voyage energy")
            low_flash = 0.0
            pilot = 0.0
            for fuel, fuel_row in data["fuels"].items():
                value = burn[sid, vid, fuel]
                if value <= tol:
                    continue
                max_share = data["elig"].get((cls, fuel))
                if max_share is None:
                    errors.append(f"{sid},{vid} burns incompatible fuel {fuel}")
                elif value > max_share * max(1.0, burn_total) + tol:
                    errors.append(f"{sid},{vid} exceeds per-voyage share cap for {fuel}")
                if int(fuel_row["low_flashpoint_flag"]):
                    low_flash += value
                if fuel in PILOT_FUELS:
                    pilot += value
                tonnes = value / fnum(fuel_row, "energy_mwh_per_tonne")
                supply_used[month, port, fuel] += tonnes
                fuel_cost += tonnes * fnum(fuel_row, "spot_price_base_usd_per_tonne") * data["price_mult"][sid, fuel] * 0.0
                total_ghg += value * fnum(fuel_row, "ghg_g_per_mj")
                total_energy += value
                route_energy[route] += value
                if int(fuel_row["renewable_flag"]):
                    renewable_energy += value
                    route_renew[route] += value
                carbon_cost += value * fnum(fuel_row, "co2_tonnes_per_mwh") * fnum(data["routes"][route], "eu_ets_coverage_factor") * fnum(srow, "carbon_price_usd_per_tonne_co2")
            if pilot + tol < fnum(data["classes"][cls], "pilot_fuel_ratio") * low_flash:
                errors.append(f"{sid},{vid} misses required pilot-fuel support")
            ops_used[month, port] += shore_val
            shore_cost += shore_val * fnum(data["ports"][port], "shore_power_price_usd_per_mwh")
            total_ghg += shore_val * float(data["config"]["shore_power_ghg_g_per_mj"])
            total_energy += shore_val
        for key, tonnes in spot.items():
            s, month, port, fuel = key
            if s == sid:
                fuel_cost += tonnes * fnum(data["fuels"][fuel], "spot_price_base_usd_per_tonne") * data["price_mult"][sid, fuel]
        for key, tonnes in supply_used.items():
            month, port, fuel = key
            available = contract[month, port, fuel] + spot[sid, month, port, fuel]
            if tonnes > available + max(tol, 1e-5 * max(1.0, tonnes)):
                errors.append(f"{sid},{month},{port},{fuel} burns more fuel mass than purchased")
            tank_limit = fnum(data["contract"][month, port, fuel], "working_tank_limit_tonnes")
            if available > tank_limit + tol:
                errors.append(f"{sid},{month},{port},{fuel} exceeds working tank turnover limit")
        for (month, port), value in ops_used.items():
            limit = fnum(data["ports"][port], "monthly_ops_mwh_limit")
            if value > limit + tol:
                errors.append(f"{sid},{month},{port} exceeds monthly OPS capacity")
        if total_ghg > float(data["config"]["ghg_intensity_limit_g_per_mj"]) * total_energy + tol:
            errors.append(f"{sid} exceeds annual GHG intensity limit")
        if renewable_energy + tol < float(data["config"]["fleet_min_renewable_energy_share"]) * total_energy:
            errors.append(f"{sid} misses fleet renewable-energy share")
        for route, erow in data["routes"].items():
            if route_energy[route] > tol and route_renew[route] + tol < fnum(erow, "min_renewable_energy_share") * route_energy[route]:
                errors.append(f"{sid},{route} misses route renewable-energy expectation")
        scenario_cost[sid] = fuel_cost + carbon_cost + shore_cost
        scenario_ghg[sid] = total_ghg / max(1.0, total_energy)
        scenario_energy[sid] = total_energy
        scenario_renewable[sid] = renewable_energy / max(1.0, total_energy)

    expected_cost = sum(probs[s] * scenario_cost[s] for s in scenario_cost)
    cvar_cost = weighted_cvar(scenario_cost, probs, float(data["config"]["cvar_alpha"]))
    objective = expected_cost + float(data["config"]["risk_weight"]) * cvar_cost
    return {
        "environment": ENV_NAME,
        "feasible": not errors,
        "objective": objective,
        "total_cost": objective,
        "expected_cost": expected_cost,
        "cvar_cost": cvar_cost,
        "fixed_contract_cost": fixed_contract_cost,
        "mean_ghg_intensity": sum(probs[s] * scenario_ghg[s] for s in scenario_ghg),
        "min_renewable_share": min(scenario_renewable.values()) if scenario_renewable else 0.0,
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

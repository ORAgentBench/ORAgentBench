#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, PILOT_FUELS, evaluate, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    model = Model("maritime_fueleu_bunker_blending_lp")
    contract = {
        key: model.addVar(lb=0.0, name=f"contract[{key[0]},{key[1]},{key[2]}]")
        for key in data["contract"]
    }
    spot = {
        key: model.addVar(lb=0.0, name=f"spot[{key[0]},{key[1]},{key[2]},{key[3]}]")
        for key in data["spot"]
    }
    burn = {}
    for sid in data["scenarios"]:
        for vid, voyage in data["voyages"].items():
            cls = voyage["vessel_class"]
            for fuel in data["fuels"]:
                if (cls, fuel) in data["elig"]:
                    burn[sid, vid, fuel] = model.addVar(lb=0.0, name=f"burn[{sid},{vid},{fuel}]")
    shore = {
        (sid, vid): model.addVar(lb=0.0, name=f"shore[{sid},{vid}]")
        for sid in data["scenarios"]
        for vid in data["voyages"]
    }
    z = model.addVar(lb=None, name="cvar_z")
    eta = {sid: model.addVar(lb=0.0, name=f"cvar_eta[{sid}]") for sid in data["scenarios"]}

    for key, row in data["contract"].items():
        model.addCons(contract[key] >= float(row["min_contract_tonnes"]))
        model.addCons(contract[key] <= float(row["max_contract_tonnes"]))
    for key, row in data["spot"].items():
        model.addCons(spot[key] <= float(row["spot_capacity_tonnes"]))

    scenario_cost = {}
    for sid, srow in data["scenarios"].items():
        supply_used = {}
        ops_used = {}
        route_energy = {}
        route_renew = {}
        total_ghg_terms = []
        total_energy_terms = []
        renewable_terms = []
        carbon_terms = []
        shore_cost_terms = []
        for vid, voyage in data["voyages"].items():
            month = int(voyage["month"])
            port = voyage["departure_port"]
            cls = voyage["vessel_class"]
            route = voyage["route_id"]
            sea = float(voyage["sea_energy_mwh"])
            berth = float(voyage["berth_energy_mwh"])
            sh = shore[sid, vid]
            model.addCons(sh <= berth)
            model.addCons(sh >= float(voyage["min_ops_share"]) * berth)
            if int(data["ports"][port]["ops_available"]) == 0:
                model.addCons(sh == 0.0)
            burn_vars = [burn[sid, vid, fuel] for fuel in data["fuels"] if (sid, vid, fuel) in burn]
            burn_total = quicksum(burn_vars)
            model.addCons(burn_total + sh == sea + berth)
            low_flash = quicksum(
                burn[sid, vid, fuel]
                for fuel in data["fuels"]
                if (sid, vid, fuel) in burn and int(data["fuels"][fuel]["low_flashpoint_flag"])
            )
            pilot = quicksum(burn[sid, vid, fuel] for fuel in PILOT_FUELS if (sid, vid, fuel) in burn)
            model.addCons(pilot >= float(data["classes"][cls]["pilot_fuel_ratio"]) * low_flash)
            for fuel in data["fuels"]:
                if (sid, vid, fuel) not in burn:
                    continue
                var = burn[sid, vid, fuel]
                model.addCons(var <= data["elig"][cls, fuel] * burn_total)
                mass = var / float(data["fuels"][fuel]["energy_mwh_per_tonne"])
                supply_used[month, port, fuel] = supply_used.get((month, port, fuel), 0) + mass
                total_ghg_terms.append(var * float(data["fuels"][fuel]["ghg_g_per_mj"]))
                total_energy_terms.append(var)
                route_energy[route] = route_energy.get(route, 0) + var
                if int(data["fuels"][fuel]["renewable_flag"]):
                    renewable_terms.append(var)
                    route_renew[route] = route_renew.get(route, 0) + var
                carbon_terms.append(
                    var
                    * float(data["fuels"][fuel]["co2_tonnes_per_mwh"])
                    * float(data["routes"][route]["eu_ets_coverage_factor"])
                    * float(srow["carbon_price_usd_per_tonne_co2"])
                )
            ops_used[month, port] = ops_used.get((month, port), 0) + sh
            shore_cost_terms.append(sh * float(data["ports"][port]["shore_power_price_usd_per_mwh"]))
            total_ghg_terms.append(sh * float(data["config"]["shore_power_ghg_g_per_mj"]))
            total_energy_terms.append(sh)
        for key, expr in supply_used.items():
            month, port, fuel = key
            model.addCons(expr <= contract[month, port, fuel] + spot[sid, month, port, fuel])
            model.addCons(
                contract[month, port, fuel] + spot[sid, month, port, fuel]
                <= float(data["contract"][month, port, fuel]["working_tank_limit_tonnes"])
            )
        for (month, port), expr in ops_used.items():
            model.addCons(expr <= float(data["ports"][port]["monthly_ops_mwh_limit"]))
        model.addCons(
            quicksum(total_ghg_terms)
            <= float(data["config"]["ghg_intensity_limit_g_per_mj"]) * quicksum(total_energy_terms)
        )
        model.addCons(
            quicksum(renewable_terms)
            >= float(data["config"]["fleet_min_renewable_energy_share"]) * quicksum(total_energy_terms)
        )
        for route, expr in route_energy.items():
            model.addCons(route_renew.get(route, 0) >= float(data["routes"][route]["min_renewable_energy_share"]) * expr)
        fixed_contract_cost = quicksum(
            contract[key] * float(data["fuels"][key[2]]["contract_price_usd_per_tonne"]) for key in contract
        )
        spot_cost = quicksum(
            spot[key]
            * float(data["fuels"][key[3]]["spot_price_base_usd_per_tonne"])
            * data["price_mult"][sid, key[3]]
            for key in spot
            if key[0] == sid
        )
        scenario_cost[sid] = fixed_contract_cost + spot_cost + quicksum(carbon_terms) + quicksum(shore_cost_terms)
        model.addCons(eta[sid] >= scenario_cost[sid] - z)

    probs = {sid: float(row["probability"]) for sid, row in data["scenarios"].items()}
    expected_cost = quicksum(probs[sid] * scenario_cost[sid] for sid in data["scenarios"])
    cvar = z + quicksum(probs[sid] * eta[sid] for sid in data["scenarios"]) / (1.0 - float(data["config"]["cvar_alpha"]))
    model.setObjective(expected_cost + float(data["config"]["risk_weight"]) * cvar, "minimize")
    return model, contract, spot, burn, shore


def write_solution(path: Path, model: Model, contract: dict, spot: dict, burn: dict, shore: dict, env_dir: Path) -> None:
    data = load_data(env_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "scenario_id", "month", "port_id", "voyage_id", "fuel_id", "value"])
        writer.writeheader()
        for (month, port, fuel), var in sorted(contract.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "contract", "scenario_id": "", "month": month, "port_id": port, "voyage_id": "", "fuel_id": fuel, "value": f"{value:.10f}"})
        for (sid, month, port, fuel), var in sorted(spot.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "spot", "scenario_id": sid, "month": month, "port_id": port, "voyage_id": "", "fuel_id": fuel, "value": f"{value:.10f}"})
        for (sid, vid, fuel), var in sorted(burn.items()):
            value = model.getVal(var)
            if value > 1e-7:
                voyage = data["voyages"][vid]
                writer.writerow({"row_type": "burn", "scenario_id": sid, "month": voyage["month"], "port_id": voyage["departure_port"], "voyage_id": vid, "fuel_id": fuel, "value": f"{value:.10f}"})
        for (sid, vid), var in sorted(shore.items()):
            value = model.getVal(var)
            if value > 1e-7:
                voyage = data["voyages"][vid]
                writer.writerow({"row_type": "shore_power", "scenario_id": sid, "month": voyage["month"], "port_id": voyage["departure_port"], "voyage_id": vid, "fuel_id": "", "value": f"{value:.10f}"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/maritime_fueleu_bunker_blending_lp_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, contract, spot, burn, shore = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, contract, spot, burn, shore, args.env_dir)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(json.dumps({
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "mip_gap": model.getGap(),
        "solution": str(args.output),
        "evaluation_objective": evaluation["objective"],
        "mean_ghg_intensity": evaluation["mean_ghg_intensity"],
        "min_renewable_share": evaluation["min_renewable_share"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

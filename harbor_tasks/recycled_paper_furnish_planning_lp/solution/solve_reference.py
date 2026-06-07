#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    model = Model("recycled_paper_furnish_planning_lp")
    weeks = sorted(data["weeks"])
    contract = {k: model.addVar(lb=0.0, name=f"contract[{k[0]},{k[1]}]") for k in data["contracts"]}
    spot = {k: model.addVar(lb=0.0, name=f"spot[{k[0]},{k[1]},{k[2]}]") for k in data["spot"]}
    production = {
        (sid, week, m, g): model.addVar(lb=0.0, name=f"production[{sid},{week},{m},{g}]")
        for sid in data["scenarios"]
        for week in weeks
        for (m, g) in data["machine_grade"]
    }
    furnish = {}
    for sid in data["scenarios"]:
        for week in weeks:
            for (m, g) in data["machine_grade"]:
                for source in data["sources"]:
                    if (g, source) not in data["bans"]:
                        furnish[sid, week, m, g, source] = model.addVar(lb=0.0, name=f"furnish[{sid},{week},{m},{g},{source}]")
    inventory = {
        (sid, week, g): model.addVar(lb=0.0, name=f"inventory[{sid},{week},{g}]")
        for sid in data["scenarios"]
        for week in weeks
        for g in data["grades"]
    }
    shortfall = {
        (sid, week, g): model.addVar(lb=0.0, name=f"shortfall[{sid},{week},{g}]")
        for sid in data["scenarios"]
        for week in weeks
        for g in data["grades"]
    }
    z = model.addVar(lb=None, name="cvar_z")
    eta = {sid: model.addVar(lb=0.0, name=f"eta[{sid}]") for sid in data["scenarios"]}
    for k, row in data["contracts"].items():
        model.addCons(contract[k] >= float(row["min_contract_tonnes"]))
        model.addCons(contract[k] <= float(row["max_contract_tonnes"]))
    for k, row in data["spot"].items():
        model.addCons(spot[k] <= float(row["spot_available_tonnes"]))
    recycled_sources = {s for s, r in data["sources"].items() if r["source_type"] == "recycled"}
    scenario_cost = {}
    fixed_contract_cost = quicksum(contract[k] * float(data["sources"][k[1]]["contract_cost_per_tonne"]) for k in contract)
    for sid in data["scenarios"]:
        cost_terms = [fixed_contract_cost]
        source_used = {}
        for week in weeks:
            for m in data["machines"]:
                machine_total = []
                chem_terms = []
                cod_terms = []
                for g in data["grades"]:
                    if (m, g) not in data["machine_grade"]:
                        continue
                    prod = production[sid, week, m, g]
                    model.addCons(prod <= float(data["machine_grade"][m, g]["max_weekly_tonnes"]))
                    machine_total.append(prod)
                    flow_terms = []
                    brightness = []
                    strength = []
                    ash = []
                    stickies = []
                    recycled = []
                    reject = []
                    yielded = []
                    for source in data["sources"]:
                        key = (sid, week, m, g, source)
                        if key not in furnish:
                            continue
                        var = furnish[key]
                        src = data["sources"][source]
                        q = data["quality"][sid, source]
                        y = float(src["yield_rate"]) * float(q["yield_multiplier"])
                        flow_terms.append(var)
                        yielded.append(var * y)
                        brightness.append(var * (float(src["brightness"]) + float(q["brightness_delta"])))
                        strength.append(var * float(src["strength"]) * float(q["strength_multiplier"]))
                        ash.append(var * float(src["ash_pct"]))
                        stickies.append(var * float(src["stickies_ppm"]) * float(q["stickies_multiplier"]))
                        reject.append(var * float(src["reject_rate"]))
                        source_used[week, source] = source_used.get((week, source), 0) + var
                        if source in recycled_sources:
                            recycled.append(var)
                    model.addCons(quicksum(yielded) == prod)
                    gr = data["grades"][g]
                    model.addCons(quicksum(brightness) >= float(gr["min_brightness"]) * quicksum(flow_terms))
                    model.addCons(quicksum(strength) >= float(gr["min_strength"]) * quicksum(flow_terms))
                    model.addCons(quicksum(ash) <= float(gr["max_ash_pct"]) * quicksum(flow_terms))
                    model.addCons(quicksum(stickies) <= float(gr["max_stickies_ppm"]) * quicksum(flow_terms))
                    model.addCons(quicksum(recycled) >= float(gr["min_recycled_share"]) * quicksum(flow_terms))
                    model.addCons(quicksum(recycled) <= float(gr["max_recycled_share"]) * quicksum(flow_terms))
                    chem_terms.extend(stickies)
                    cod_terms.extend(ash)
                    cost_terms.append(prod * (float(data["machines"][m]["conversion_cost_per_tonne"]) + float(data["config"]["energy_mwh_per_tonne"]) * float(data["weeks"][week]["energy_price_usd_per_mwh"])))
                    cost_terms.append(quicksum(reject) * float(data["weeks"][week]["landfill_cost_per_reject_tonne"]))
                model.addCons(quicksum(machine_total) <= float(data["machines"][m]["weekly_capacity_tonnes"]))
                model.addCons(quicksum(chem_terms) * float(data["config"]["deinking_chemical_kg_per_stickies_ppm_tonne"]) <= float(data["machines"][m]["deinking_chemical_limit_kg"]))
                model.addCons(quicksum(cod_terms) * float(data["config"]["cod_kg_per_ash_pct_tonne"]) <= float(data["machines"][m]["effluent_cod_limit_kg"]))
            for g in data["grades"]:
                demand = data["base_demand"][week, g] * data["demand_mult"][sid, week, g]
                prod_grade = quicksum(production[sid, week, m, g] for m in data["machines"] if (m, g) in data["machine_grade"])
                prev = float(data["initial"][g]) if week == 1 else inventory[sid, week - 1, g]
                model.addCons(prev + prod_grade + shortfall[sid, week, g] == demand + inventory[sid, week, g])
                model.addCons(shortfall[sid, week, g] <= float(data["config"]["max_shortfall_fraction"]) * demand)
                cost_terms.append(inventory[sid, week, g] * float(data["grades"][g]["inventory_cost_per_tonne_week"]))
                cost_terms.append(shortfall[sid, week, g] * float(data["grades"][g]["shortfall_penalty_per_tonne"]))
            model.addCons(quicksum(inventory[sid, week, g] for g in data["grades"]) <= float(data["weeks"][week]["warehouse_limit_tonnes"]))
        for week in weeks:
            for source in data["sources"]:
                model.addCons(source_used.get((week, source), 0) <= contract[week, source] + spot[sid, week, source])
                cost_terms.append(spot[sid, week, source] * float(data["sources"][source]["contract_cost_per_tonne"]) * float(data["contracts"][week, source]["spot_cost_multiplier"]))
        for g, gr in data["grades"].items():
            model.addCons(inventory[sid, weeks[-1], g] >= float(gr["target_final_inventory_tonnes"]))
        scenario_cost[sid] = quicksum(cost_terms)
        model.addCons(eta[sid] >= scenario_cost[sid] - z)
    probs = {sid: float(row["probability"]) for sid, row in data["scenarios"].items()}
    expected = quicksum(probs[sid] * scenario_cost[sid] for sid in data["scenarios"])
    cvar = z + quicksum(probs[sid] * eta[sid] for sid in data["scenarios"]) / (1.0 - float(data["config"]["cvar_alpha"]))
    model.setObjective(expected + float(data["config"]["risk_weight"]) * cvar, "minimize")
    return model, contract, spot, furnish, production, inventory, shortfall


def write_solution(path: Path, model: Model, contract: dict, spot: dict, furnish: dict, production: dict, inventory: dict, shortfall: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "scenario_id", "week", "machine_id", "grade_id", "source_id", "value"])
        writer.writeheader()
        for (week, source), var in sorted(contract.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "contract", "scenario_id": "", "week": week, "machine_id": "", "grade_id": "", "source_id": source, "value": f"{value:.10f}"})
        for (sid, week, source), var in sorted(spot.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "spot", "scenario_id": sid, "week": week, "machine_id": "", "grade_id": "", "source_id": source, "value": f"{value:.10f}"})
        for (sid, week, m, g, source), var in sorted(furnish.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "furnish", "scenario_id": sid, "week": week, "machine_id": m, "grade_id": g, "source_id": source, "value": f"{value:.10f}"})
        for (sid, week, m, g), var in sorted(production.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "production", "scenario_id": sid, "week": week, "machine_id": m, "grade_id": g, "source_id": "", "value": f"{value:.10f}"})
        for (sid, week, g), var in sorted(inventory.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "inventory", "scenario_id": sid, "week": week, "machine_id": "", "grade_id": g, "source_id": "", "value": f"{value:.10f}"})
        for (sid, week, g), var in sorted(shortfall.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "shortfall", "scenario_id": sid, "week": week, "machine_id": "", "grade_id": g, "source_id": "", "value": f"{value:.10f}"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/recycled_paper_furnish_planning_lp_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, contract, spot, furnish, production, inventory, shortfall = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, contract, spot, furnish, production, inventory, shortfall)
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
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

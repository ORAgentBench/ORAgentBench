#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, f, load_data
def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir); model = Model("IndustryOR_6_easy")
    products, customers, materials = data["products"], data["customers"], data["materials"]
    production = {p: model.addVar(lb=0, name=f"production[{p}]") for p in products}
    subcontract = {p: model.addVar(lb=0, name=f"subcontract[{p}]") for p in products}
    inventory = {p: model.addVar(lb=0, name=f"inventory[{p}]") for p in products}
    procure = {m: model.addVar(lb=0, name=f"procure[{m}]") for m in materials}
    ship = {(c,p): model.addVar(lb=0, name=f"ship[{c},{p}]") for c,p in data["demand"]}
    model.setObjective(
        quicksum(f(products[p], "conversion_cost") * production[p] + f(data["subcontract"][p], "unit_cost") * subcontract[p] + f(products[p], "holding_cost") * inventory[p] for p in products)
        + quicksum(f(materials[m], "cost_per_unit") * procure[m] for m in materials),
        "minimize")
    model.addCons(quicksum(f(products[p], "processing_hours_per_unit") * production[p] for p in products) <= float(data["config"]["labor_capacity_hours"]))
    model.addCons(quicksum(f(products[p], "warehouse_space_units") * inventory[p] for p in products) <= float(data["config"]["warehouse_capacity_units"]))
    for p, row in products.items():
        model.addCons(production[p] <= f(row, "max_production")); model.addCons(subcontract[p] <= f(data["subcontract"][p], "max_units"))
        shipped = quicksum(ship[c,p] for c in customers); dem = sum(data["demand"][(c,p)] for c in customers)
        model.addCons(inventory[p] == f(row, "initial_inventory") + production[p] + subcontract[p] - shipped)
        model.addCons(shipped >= f(row, "min_fill_rate") * dem)
    for c,p in data["demand"]: model.addCons(ship[c,p] <= data["demand"][(c,p)])
    for m in materials:
        required = quicksum(data["bom"][(p,m)] * production[p] for p in products if (p,m) in data["bom"])
        model.addCons(procure[m] == required); model.addCons(procure[m] <= f(materials[m], "max_available_units"))
    return model, {"production": production, "subcontract": subcontract, "inventory": inventory, "procure_material": procure, "ship": ship}, data
def write_solution(path: Path, model: Model, v: dict, data: dict):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["variable", "product", "customer", "material", "quantity"]); w.writeheader()
        def emit(var, qty, product="", customer="", material=""):
            if model.getVal(qty) > 1e-7: w.writerow({"variable": var, "product": product, "customer": customer, "material": material, "quantity": f"{model.getVal(qty):.10f}"})
        for p in data["products"]:
            emit("production", v["production"][p], product=p); emit("subcontract", v["subcontract"][p], product=p); emit("inventory", v["inventory"][p], product=p)
        for m in data["materials"]: emit("procure_material", v["procure_material"][m], material=m)
        for c,p in data["demand"]: emit("ship", v["ship"][c,p], product=p, customer=c)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path); ap.add_argument("--output", default=Path("/private/tmp/IndustryOR_6_easy_reference_solution.csv"), type=Path); ap.add_argument("--time-limit", default=60.0, type=float); ap.add_argument("--quiet", action="store_true"); args=ap.parse_args()
    model, v, data = build_model(args.env_dir); model.setParam("limits/time", args.time_limit); model.setParam("limits/gap", float(data["config"]["solver_mip_gap"]))
    if args.quiet: model.setParam("display/verblevel", 0)
    model.optimize(); write_solution(args.output, model, v, data); ev = evaluate(args.output, args.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev, indent=2))
    print(json.dumps({"status": str(model.getStatus()), "objective": model.getObjVal(), "best_bound": model.getDualbound(), "mip_gap": model.getGap(), "solution": str(args.output), "evaluation_total_cost": ev["total_cost"], "objective_components": ev["objective_components"]}, indent=2, sort_keys=True))
if __name__ == "__main__": main()

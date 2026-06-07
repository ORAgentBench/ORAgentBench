#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,f,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); model=Model("IndustryOR_12_easy"); p=data["products"]; chs=data["channels"]
    production={prod:model.addVar(lb=0,name=f"production[{prod}]") for prod in p}; inventory={prod:model.addVar(lb=0,name=f"inventory[{prod}]") for prod in p}
    fulfill={(ch,d,s):model.addVar(lb=0,name=f"fulfill[{ch},{d},{s}]") for ch in chs for d,s in data["subs"] if int(float(data["subs"][(d,s)]["allowed"]))==1}
    model.setObjective(quicksum(f(r,"base_variable_cost")*production[prod] for prod,r in p.items()) + quicksum(f(data["subs"][(d,s)],"unit_substitution_cost")*fulfill[ch,d,s] for ch,d,s in fulfill), "minimize")
    model.addCons(quicksum(production[prod] for prod in p) <= float(data["config"]["production_capacity_units"]))
    for prod,r in p.items():
        model.addCons(production[prod] <= f(r,"max_production"))
        used=quicksum(fulfill[ch,d,prod] for ch in chs for d in p if (ch,d,prod) in fulfill)
        model.addCons(inventory[prod] == f(r,"initial_inventory")+production[prod]-used)
        model.addCons(inventory[prod] >= f(r,"terminal_min_inventory"))
    for ch,prod in data["demand"]:
        model.addCons(quicksum(fulfill[ch,prod,s] for s in p if (ch,prod,s) in fulfill) == data["demand"][(ch,prod)])
    return model,{"production":production,"inventory":inventory,"fulfillment":fulfill},data
def write_solution(path,model,v,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["variable","channel","demand_product","supply_product","quantity"]); w.writeheader()
        def emit(var,val,ch="",d="",s=""):
            q=model.getVal(val)
            if q>1e-7: w.writerow({"variable":var,"channel":ch,"demand_product":d,"supply_product":s,"quantity":f"{q:.10f}"})
        for prod in data["products"]:
            emit("production",v["production"][prod],d=prod); emit("inventory",v["inventory"][prod],d=prod)
        for ch,d,s in v["fulfillment"]: emit("fulfillment",v["fulfillment"][ch,d,s],ch,d,s)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); ap.add_argument("--output",default=Path("/private/tmp/IndustryOR_12_easy_reference_solution.csv"),type=Path); ap.add_argument("--time-limit",default=60.0,type=float); ap.add_argument("--quiet",action="store_true"); args=ap.parse_args()
    model,v,data=build_model(args.env_dir); model.setParam("limits/time",args.time_limit); model.setParam("limits/gap",float(data["config"]["solver_mip_gap"]))
    if args.quiet: model.setParam("display/verblevel",0)
    model.optimize(); write_solution(args.output,model,v,data); ev=evaluate(args.output,args.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2))
    print(json.dumps({"status":str(model.getStatus()),"objective":model.getObjVal(),"best_bound":model.getDualbound(),"mip_gap":model.getGap(),"solution":str(args.output),"evaluation_objective":ev["objective"],"objective_components":ev["objective_components"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

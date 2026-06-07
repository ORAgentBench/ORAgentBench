#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,f,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); model=Model("IndustryOR_9_easy")
    p=data["products"]; c=data["channels"]; demand=data["demand"]
    production={prod:model.addVar(lb=0,name=f"production[{prod}]") for prod in p}; outsourcing={prod:model.addVar(lb=0,name=f"outsourcing[{prod}]") for prod in p}; inventory={prod:model.addVar(lb=0,name=f"inventory[{prod}]") for prod in p}; sales={(ch,prod):model.addVar(lb=0,name=f"sales[{ch},{prod}]") for ch,prod in demand}
    revenue=quicksum(f(p[prod],"sales_price")*f(c[ch],"price_multiplier")*sales[ch,prod] for ch,prod in demand)
    cost=quicksum(f(r,"unit_cost")*production[prod]+f(r,"outsource_cost")*outsourcing[prod]+f(r,"holding_cost")*inventory[prod] for prod,r in p.items())
    model.setObjective(revenue-cost,"maximize")
    model.addCons(quicksum(f(r,"labor_hours")*production[prod] for prod,r in p.items()) <= float(data["config"]["labor_capacity_hours"]))
    model.addCons(quicksum(f(r,"warehouse_space_units")*inventory[prod] for prod,r in p.items()) <= float(data["config"]["warehouse_capacity_units"]))
    for prod,r in p.items():
        model.addCons(production[prod] <= f(r,"max_production")); model.addCons(outsourcing[prod] <= f(r,"max_outsource"))
        sold=quicksum(sales[ch,prod] for ch in c); dem=sum(demand[(ch,prod)] for ch in c)
        model.addCons(inventory[prod] == f(r,"initial_inventory")+production[prod]+outsourcing[prod]-sold); model.addCons(sold >= f(r,"min_fill_rate")*dem)
    for ch,prod in demand: model.addCons(sales[ch,prod] <= demand[(ch,prod)])
    return model,{"production":production,"outsourcing":outsourcing,"inventory":inventory,"sales":sales},data
def write_solution(path,model,v,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=["variable","product","channel","quantity"]); w.writeheader()
        def emit(var, val, product, channel=""):
            q=model.getVal(val)
            if q>1e-7: w.writerow({"variable":var,"product":product,"channel":channel,"quantity":f"{q:.10f}"})
        for prod in data["products"]:
            emit("production",v["production"][prod],prod); emit("outsourcing",v["outsourcing"][prod],prod); emit("inventory",v["inventory"][prod],prod)
        for ch,prod in data["demand"]: emit("sales",v["sales"][ch,prod],prod,ch)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); ap.add_argument("--output",default=Path("/private/tmp/IndustryOR_9_easy_reference_solution.csv"),type=Path); ap.add_argument("--time-limit",default=60.0,type=float); ap.add_argument("--quiet",action="store_true"); args=ap.parse_args()
    model,v,data=build_model(args.env_dir); model.setParam("limits/time",args.time_limit); model.setParam("limits/gap",float(data["config"]["solver_mip_gap"]))
    if args.quiet: model.setParam("display/verblevel",0)
    model.optimize(); write_solution(args.output,model,v,data); ev=evaluate(args.output,args.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2))
    print(json.dumps({"status":str(model.getStatus()),"objective":model.getObjVal(),"best_bound":model.getDualbound(),"mip_gap":model.getGap(),"solution":str(args.output),"evaluation_profit":ev["profit"],"objective_components":ev["objective_components"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

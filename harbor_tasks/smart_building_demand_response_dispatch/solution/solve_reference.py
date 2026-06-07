#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model,quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("smart_building_demand_response_dispatch")
    shed={(z,p):m.addVar(lb=0,name=f"shed[{z},{p}]") for (z,p) in data["loads"]}; reb={(z,p):m.addVar(lb=0,name=f"reb[{z},{p}]") for (z,p) in data["loads"]}; unmet={p:m.addVar(lb=0,name=f"unmet[{p}]") for p in data["periods"]}
    for p,row in data["periods"].items(): m.addCons(quicksum(shed[z,p] for z in data["zones"]) + unmet[p] >= float(row["event_request_kw"]))
    periods=sorted(data["periods"], key=lambda p:int(data["periods"][p]["period_index"]))
    for z,zrow in data["zones"].items():
        m.addCons(quicksum(shed[z,p]*int(data["loads"][(z,p)]["occupied"])/float(zrow["thermal_mass_score"]) for p in data["periods"]) <= float(zrow["comfort_budget_degree_hr"]))
        m.addCons(quicksum(reb[z,p] for p in data["periods"]) == float(zrow["rebound_factor"])*quicksum(shed[z,p] for p in data["periods"]))
        for i,p in enumerate(periods):
            row=data["loads"][(z,p)]; m.addCons(shed[z,p] <= float(row["max_shed_kw"])); m.addCons(reb[z,p] <= float(row["max_rebound_kw"])); m.addCons(float(row["baseline_kw"])-shed[z,p] >= float(row["critical_min_kw"]))
            m.addCons(quicksum(reb[z,pp] for pp in periods[:i+1]) <= float(zrow["rebound_factor"])*quicksum(shed[z,pp] for pp in periods[:i]))
    obj=quicksum(unmet[p]*float(data["config"]["unmet_request_penalty_per_kw"]) for p in unmet)
    obj += quicksum(shed[z,p]*float(data["zones"][z]["shed_penalty_per_kw"]) + reb[z,p]*float(data["periods"][p]["energy_price_per_kwh"]) for (z,p) in shed)
    m.setObjective(obj,"minimize"); return m,shed,reb,unmet
def write_solution(path,model,shed,reb,unmet):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","zone_id","period","value"]); w.writeheader()
        for (z,p),v in sorted(shed.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"shed","zone_id":z,"period":p,"value":f"{val:.10f}"})
        for (z,p),v in sorted(reb.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"rebound","zone_id":z,"period":p,"value":f"{val:.10f}"})
        for p,v in sorted(unmet.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"unmet_request","zone_id":"","period":p,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/smart_building_demand_response_dispatch_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,shed,reb,unmet=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,shed,reb,unmet); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

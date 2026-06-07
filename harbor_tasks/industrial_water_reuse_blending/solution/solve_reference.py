#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, QUALS, evaluate, load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("industrial_water_reuse_blending")
    flow={(s,u):m.addVar(lb=0,name=f"flow[{s},{u}]") for (s,u) in data["lanes"]}
    short={u:m.addVar(lb=0,name=f"short[{u}]") for u in data["users"]}
    for s,row in data["sources"].items(): m.addCons(quicksum(flow[s,u] for u in data["users"] if (s,u) in flow) <= float(row["available_m3"]))
    for (s,u),lane in data["lanes"].items(): m.addCons(flow[s,u] <= float(lane["lane_capacity_m3"]))
    for u,row in data["users"].items():
        delivered=quicksum(flow[s,u] for s in data["sources"] if (s,u) in flow); demand=float(row["demand_m3"])
        m.addCons(delivered + short[u] == demand); m.addCons(short[u] <= (1.0-float(row["minimum_service_rate"]))*demand)
        for q,maxq in QUALS: m.addCons(quicksum(float(data["sources"][s][q])*flow[s,u] for s in data["sources"] if (s,u) in flow) <= float(row[maxq])*delivered)
    obj=quicksum(flow[s,u]*(float(data["sources"][s]["base_cost_per_m3"])+float(data["lanes"][(s,u)]["transfer_cost_per_m3"])) for (s,u) in flow) + quicksum(short[u]*float(data["config"]["shortfall_penalty_per_m3"]) for u in short)
    m.setObjective(obj,"minimize"); return m,flow,short
def write_solution(path,model,flow,short):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","source_id","user_id","value"]); w.writeheader()
        for (s,u),var in sorted(flow.items()):
            val=model.getVal(var)
            if val>1e-7: w.writerow({"row_type":"flow","source_id":s,"user_id":u,"value":f"{val:.10f}"})
        for u,var in sorted(short.items()):
            val=model.getVal(var)
            if val>1e-7: w.writerow({"row_type":"shortfall","source_id":"","user_id":u,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/industrial_water_reuse_blending_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,flow,short=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,flow,short); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

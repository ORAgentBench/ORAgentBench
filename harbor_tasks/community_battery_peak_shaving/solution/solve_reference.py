#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); cfg=data["config"]; m=Model("community_battery_peak_shaving")
    keys=[(s,p) for s in data["sites"] for p in data["periods"]]
    gi={k:m.addVar(lb=0,name=f"grid[{k}]") for k in keys}; ch={k:m.addVar(lb=0,name=f"charge[{k}]") for k in keys}; dis={k:m.addVar(lb=0,name=f"dis[{k}]") for k in keys}; soc={k:m.addVar(lb=0,name=f"soc[{k}]") for k in keys}; uns={k:m.addVar(lb=0,name=f"uns[{k}]") for k in keys}; peak=m.addVar(lb=0,name="peak")
    for p in data["periods"]: m.addCons(quicksum(gi[s,p] for s in data["sites"]) <= peak)
    for s,row in data["sites"].items():
        prev=None
        for p in data["periods"]:
            load=data["load"][(s,p)]
            m.addCons(gi[s,p]+dis[s,p]+float(load["solar_kw"])+uns[s,p] == float(load["base_load_kw"])+ch[s,p])
            m.addCons(gi[s,p] <= float(row["grid_import_limit_kw"])); m.addCons(ch[s,p] <= float(row["max_charge_kw"])); m.addCons(dis[s,p] <= float(row["max_discharge_kw"])); m.addCons(uns[s,p] <= float(load["critical_load_kw"]))
            prev_soc=float(row["initial_soc_kwh"]) if prev is None else soc[s,prev]
            m.addCons(soc[s,p] == prev_soc + float(cfg["charge_efficiency"])*ch[s,p] - dis[s,p]/float(cfg["discharge_efficiency"]))
            m.addCons(soc[s,p] >= float(row["reserve_min_kwh"])); m.addCons(soc[s,p] <= float(row["capacity_kwh"]))
            prev=p
        m.addCons(soc[s,data["periods"][-1]] >= float(row["initial_soc_kwh"])*float(cfg["final_soc_min_fraction_of_initial"]))
    obj=peak*float(cfg["peak_charge_cost_per_kw"])
    for s,row in data["sites"].items():
        for p in data["periods"]:
            obj += gi[s,p]*float(data["period_data"][p]["tariff_per_kwh"]) + (ch[s,p]+dis[s,p])*float(row["cycle_cost_per_kwh"]) + uns[s,p]*float(cfg["unserved_critical_penalty"])
    m.setObjective(obj,"minimize"); return m,gi,ch,dis,soc,uns
def write_solution(path,model,gi,ch,dis,soc,uns):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","site_id","period","value"]); w.writeheader()
        for name,coll in [("grid_import",gi),("charge",ch),("discharge",dis),("soc",soc),("unserved",uns)]:
            for (s,p),var in sorted(coll.items()):
                val=model.getVal(var)
                if name=="soc" or val>1e-7: w.writerow({"row_type":name,"site_id":s,"period":p,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/community_battery_peak_shaving_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,gi,ch,dis,soc,uns=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,gi,ch,dis,soc,uns); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

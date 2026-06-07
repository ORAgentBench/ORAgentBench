#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data, pattern_cost

def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("mass_timber_panel_cutting_plan")
    x={pid:m.addVar(lb=0,name=f"x[{pid}]") for pid in data["patterns"]}
    over={cid:m.addVar(lb=0,name=f"over[{cid}]") for cid in data["components"]}
    for lot,row in data["lots"].items():
        m.addCons(quicksum(x[pid] for pid,p in data["patterns"].items() if p["lot_id"]==lot) <= int(row["available_panels"]))
    for cid,row in data["components"].items():
        produced=quicksum(int(p["primary_pieces"])*x[pid] for pid,p in data["patterns"].items() if p["primary_component_id"]==cid) + quicksum(int(p["secondary_pieces"])*x[pid] for pid,p in data["patterns"].items() if p["secondary_component_id"]==cid)
        m.addCons(produced >= int(row["demand_pieces"]))
        m.addCons(over[cid] >= produced - int(row["demand_pieces"]))
    total=quicksum(pattern_cost(p,data)*x[pid] for pid,p in data["patterns"].items()) + quicksum(float(data["components"][cid]["overage_holding_cost"])*over[cid] for cid in data["components"])
    m.setObjective(total,"minimize"); return m,x

def write_solution(path,model,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["pattern_id","panels_used"]); w.writeheader()
        for pid,v in sorted(x.items()):
            val=model.getVal(v)
            if val>1e-8: w.writerow({"pattern_id":pid,"panels_used":f"{val:.10f}"})

def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/mass_timber_panel_cutting_plan_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,x=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,x); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_total_cost":ev["total_cost"],"panels_used":ev["panels_used"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

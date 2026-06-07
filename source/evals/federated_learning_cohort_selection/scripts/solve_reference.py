#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data

def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("federated_learning_cohort_selection")
    x={k:m.addVar(vtype="B",name=f"x[{k[0]},{k[1]}]") for k in data["scores"]}
    for c in data["clients"]:
        m.addCons(quicksum(x[c,s] for s in data["streams"] if (c,s) in x) <= 1)
    for s,row in data["streams"].items():
        selected=[x[c,s] for c in data["clients"] if (c,s) in x]
        m.addCons(quicksum(selected) >= int(row["min_clients"]))
        m.addCons(quicksum(selected) <= int(row["max_clients"]))
        m.addCons(quicksum(int(data["scores"][(c,s)]["examples"])*x[c,s] for c in data["clients"] if (c,s) in x) >= int(row["min_examples"]))
        m.addCons(quicksum(int(data["clients"][c]["secure_enclave"])*x[c,s] for c in data["clients"] if (c,s) in x) >= int(row["min_secure_enclave_clients"]))
    cfg=data["config"]
    m.addCons(quicksum(float(data["clients"][c]["privacy_cost"])*var for (c,s),var in x.items()) <= float(cfg["privacy_budget"]))
    m.addCons(quicksum(float(data["scores"][(c,s)]["upload_mb"])*var for (c,s),var in x.items()) <= float(cfg["upload_budget_mb"]))
    m.addCons(quicksum(float(data["scores"][(c,s)]["gpu_minutes"])*var for (c,s),var in x.items()) <= float(cfg["gpu_minutes_budget"]))
    profit=quicksum((float(data["scores"][(c,s)]["expected_model_gain"])-float(data["clients"][c]["privacy_cost"])-float(data["scores"][(c,s)]["gpu_minutes"])*float(cfg["gpu_minute_cost"])-float(data["scores"][(c,s)]["upload_mb"])*float(cfg["upload_mb_cost"]))*var for (c,s),var in x.items())
    m.setObjective(profit,"maximize"); return m,x

def write_solution(path,model,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["client_id","stream_id","selected"]); w.writeheader()
        for (c,s),v in sorted(x.items()):
            if model.getVal(v)>0.5: w.writerow({"client_id":c,"stream_id":s,"selected":1})

def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/federated_learning_cohort_selection_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,x=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,x); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_profit":ev["profit"],"selected_pairs":ev["selected_pairs"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

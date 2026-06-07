#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data

def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); cfg=data["config"]; depot=cfg["depot_stop_id"]; customers=[sid for sid in data["stops"] if sid!=depot]
    m=Model("autonomous_lab_courier_tsptw")
    nodes=[depot]+customers
    x={(i,j):m.addVar(vtype="B",name=f"x[{i},{j}]") for i in nodes for j in nodes if i!=j}
    t={i:m.addVar(lb=float(data["stops"][i]["earliest_min"]),ub=float(data["stops"][i]["latest_min"]),name=f"t[{i}]") for i in customers}
    m.addCons(quicksum(x[depot,j] for j in customers)==1)
    m.addCons(quicksum(x[i,depot] for i in customers)==1)
    for c in customers:
        m.addCons(quicksum(x[i,c] for i in nodes if i!=c)==1)
        m.addCons(quicksum(x[c,j] for j in nodes if j!=c)==1)
    M=float(cfg["return_deadline_min"])+200.0
    start=float(cfg["start_time_min"]); deadline=float(cfg["return_deadline_min"])
    for i in nodes:
        for j in customers:
            if i==j: continue
            travel=float(data["travel"][(i,j)]["travel_min"])
            base=start if i==depot else t[i] + float(data["stops"][i]["service_min"])
            m.addCons(t[j] >= base + travel - M*(1-x[i,j]))
    for i in customers:
        travel=float(data["travel"][(i,depot)]["travel_min"])
        m.addCons(t[i] + float(data["stops"][i]["service_min"]) + travel <= deadline + M*(1-x[i,depot]))
    total=quicksum(float(data["travel"][(i,j)]["travel_cost"])*var for (i,j),var in x.items())
    m.setObjective(total,"minimize"); return m,x,t,customers,depot,data

def write_solution(path,model,x,t,customers,depot,data):
    succ={i:j for (i,j),var in x.items() if model.getVal(var)>0.5}
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["route_order","stop_id","arrival_min","departure_min"]); w.writeheader()
        cur=depot; order=1
        while True:
            nxt=succ.get(cur)
            if nxt is None or nxt==depot: break
            arr=model.getVal(t[nxt]); dep=arr+float(data["stops"][nxt]["service_min"])
            w.writerow({"route_order":order,"stop_id":nxt,"arrival_min":f"{arr:.6f}","departure_min":f"{dep:.6f}"})
            cur=nxt; order+=1

def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/autonomous_lab_courier_tsptw_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,x,t,customers,depot,data=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,x,t,customers,depot,data); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_total_cost":ev["total_cost"],"visited_stops":ev["visited_stops"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

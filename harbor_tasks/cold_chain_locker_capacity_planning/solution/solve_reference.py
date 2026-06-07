#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, TEMPS, evaluate, load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("cold_chain_locker_capacity_planning")
    openv={l:m.addVar(vtype="B",name=f"open[{l}]") for l in data["lockers"]}
    mod={(l,t):m.addVar(vtype="I",lb=0,name=f"module[{l},{t}]") for (l,t) in data["modules"]}
    assign={(z,l):m.addVar(lb=0,name=f"assign[{z},{l}]") for (z,l) in data["arcs"]}
    unmet={z:m.addVar(lb=0,name=f"unmet[{z}]") for z in data["zones"]}
    for l,row in data["lockers"].items():
        energy=[]; staff=[]
        for t in TEMPS:
            mr=data["modules"][(l,t)]
            m.addCons(mod[l,t] <= float(mr["max_modules"])*openv[l])
            served=quicksum(assign[z,l] for z,r in data["zones"].items() if r["temperature_zone"]==t and (z,l) in assign)
            m.addCons(served <= float(mr["capacity_per_module"])*mod[l,t])
            energy.append(float(mr["energy_kwh_per_module"])*mod[l,t]); staff.append((1.4 if t=="ambient" else 2.0)*mod[l,t])
        m.addCons(quicksum(energy) <= float(row["energy_kwh_limit"])); m.addCons(quicksum(staff) <= float(row["staff_hours"]))
        m.addCons(quicksum(assign[z,l] for z in data["zones"] if (z,l) in assign) <= 100000*openv[l])
    for z,row in data["zones"].items():
        demand=float(row["orders"]); served=quicksum(assign[z,l] for l in data["lockers"] if (z,l) in assign)
        m.addCons(served + unmet[z] == demand); m.addCons(unmet[z] <= (1.0-float(row["minimum_service_rate"]))*demand)
    obj=quicksum(float(r["open_cost"])*openv[l] for l,r in data["lockers"].items())
    obj += quicksum(float(data["modules"][(l,t)]["module_cost"])*mod[l,t] for (l,t) in mod)
    obj += quicksum(float(data["arcs"][(z,l)]["delivery_cost_per_order"])*assign[z,l] for (z,l) in assign)
    obj += quicksum(float(data["config"]["unserved_penalty_per_order"])*unmet[z] for z in unmet)
    m.setObjective(obj,"minimize"); return m,openv,mod,assign,unmet
def write_solution(path,model,openv,mod,assign,unmet):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","locker_id","zone_id","temperature_zone","value"]); w.writeheader()
        for l,v in sorted(openv.items()):
            if model.getVal(v)>0.5: w.writerow({"row_type":"open","locker_id":l,"zone_id":"","temperature_zone":"","value":"1"})
        for (l,t),v in sorted(mod.items()):
            val=round(model.getVal(v))
            if val>0: w.writerow({"row_type":"module","locker_id":l,"zone_id":"","temperature_zone":t,"value":str(val)})
        for (z,l),v in sorted(assign.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"assignment","locker_id":l,"zone_id":z,"temperature_zone":"","value":f"{val:.10f}"})
        for z,v in sorted(unmet.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"unmet","locker_id":"","zone_id":z,"temperature_zone":"","value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/cold_chain_locker_capacity_planning_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,openv,mod,assign,unmet=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,openv,mod,assign,unmet); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("curbside_delivery_slot_coordination"); slot_index={s:int(r["slot_index"]) for s,r in data["slots"].items()}
    y={}; un={j:m.addVar(vtype="B",name=f"un[{j}]") for j in data["jobs"]}
    for j,row in data["jobs"].items():
        for (jj,c),e in data["elig"].items():
            if jj!=j: continue
            if int(row["temperature_control"]) and int(e["temperature_ok"])!=1: continue
            for s in data["slots"]:
                if slot_index[row["earliest_slot"]] <= slot_index[s] <= slot_index[row["latest_slot"]]:
                    y[j,c,s]=m.addVar(vtype="B",name=f"y[{j},{c},{s}]")
    for j in data["jobs"]: m.addCons(quicksum(v for (jj,_,_),v in y.items() if jj==j)+un[j]==1)
    for c,curb in data["curbs"].items():
        m.addCons(quicksum(v for (j,cc,s),v in y.items() if cc==c) <= float(curb["daily_visit_limit"]))
        for s in data["slots"]:
            m.addCons(quicksum(float(data["jobs"][j]["dwell_minutes"])*v for (j,cc,ss),v in y.items() if cc==c and ss==s) <= float(data["cap"][(c,s)]["capacity_minutes"]))
    terms=[]
    for (j,c,s),v in y.items():
        job=data["jobs"][j]; curb=data["curbs"][c]; e=data["elig"][(j,c)]
        cost=float(e["handling_cost"])+float(e["walk_minutes"])*float(job["packages"])*float(data["config"]["walk_cost_per_package_minute"])+float(data["slots"][s]["congestion_multiplier"])*float(job["dwell_minutes"])*0.18+float(curb["permit_cost_per_visit"])
        cost += max(0,slot_index[s]-slot_index[job["earliest_slot"]])*float(job["priority_weight"])*float(data["config"]["lateness_cost_per_priority_slot"])
        terms.append(cost*v)
    terms += [float(r["unserved_penalty"])*float(r["priority_weight"])*un[j] for j,r in data["jobs"].items()]
    m.setObjective(quicksum(terms),"minimize"); return m,y,un
def write_solution(path,model,y,un):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","job_id","curb_id","slot_id","value"]); w.writeheader()
        for (j,c,s),v in sorted(y.items()):
            if model.getVal(v)>0.5: w.writerow({"row_type":"assignment","job_id":j,"curb_id":c,"slot_id":s,"value":"1"})
        for j,v in sorted(un.items()):
            if model.getVal(v)>0.5: w.writerow({"row_type":"unserved","job_id":j,"curb_id":"","slot_id":"","value":"1"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/curbside_delivery_slot_coordination_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,y,un=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,y,un); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

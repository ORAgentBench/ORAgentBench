#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("shared_drone_base_delivery_assignment")
    openv={b:m.addVar(vtype="B",name=f"open[{b}]") for b in data["bases"]}
    batt={b:m.addVar(vtype="I",lb=0,name=f"battery[{b}]") for b in data["bases"]}
    assign={(z,b):m.addVar(lb=0,name=f"assign[{z},{b}]") for (z,b) in data["arcs"]}
    unmet={z:m.addVar(lb=0,name=f"unmet[{z}]") for z in data["zones"]}
    for b,row in data["bases"].items():
        flow=quicksum(assign[z,b] for z in data["zones"] if (z,b) in assign)
        sorties=quicksum(assign[z,b]/float(data["arcs"][(z,b)]["max_payload_packages"]) for z in data["zones"] if (z,b) in assign)
        hours=quicksum(assign[z,b]/float(data["arcs"][(z,b)]["max_payload_packages"])*float(data["arcs"][(z,b)]["flight_minutes"])/60.0 for z in data["zones"] if (z,b) in assign)
        m.addCons(batt[b] <= float(row["battery_slots"])*openv[b]); m.addCons(flow <= 100000*openv[b]); m.addCons(sorties <= float(row["daily_sortie_capacity"])*openv[b]); m.addCons(hours <= float(row["pilot_shift_hours"])*openv[b]); m.addCons(sorties <= 6.0*batt[b])
    for z,row in data["zones"].items():
        demand=float(row["packages"]); served=quicksum(assign[z,b] for b in data["bases"] if (z,b) in assign)
        m.addCons(served + unmet[z] == demand); m.addCons(unmet[z] <= (1.0-float(row["minimum_service_rate"]))*demand)
    terms=[float(r["open_cost"])*openv[b] + float(data["config"]["battery_lease_cost"])*batt[b] for b,r in data["bases"].items()]
    terms += [float(data["arcs"][(z,b)]["cost_per_package"])*v for (z,b),v in assign.items()]
    terms += [float(data["config"]["unserved_penalty_per_package"])*v for v in unmet.values()]
    m.setObjective(quicksum(terms),"minimize"); return m,openv,batt,assign,unmet
def write_solution(path,model,openv,batt,assign,unmet):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","base_id","zone_id","value"]); w.writeheader()
        for b,v in sorted(openv.items()):
            if model.getVal(v)>0.5: w.writerow({"row_type":"open","base_id":b,"zone_id":"","value":"1"})
        for b,v in sorted(batt.items()):
            val=round(model.getVal(v))
            if val>0: w.writerow({"row_type":"battery","base_id":b,"zone_id":"","value":str(val)})
        for (z,b),v in sorted(assign.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"assignment","base_id":b,"zone_id":z,"value":f"{val:.10f}"})
        for z,v in sorted(unmet.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"unmet","base_id":"","zone_id":z,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/shared_drone_base_delivery_assignment_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,openv,batt,assign,unmet=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,openv,batt,assign,unmet); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

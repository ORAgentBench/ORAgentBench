#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model,quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data,AGES
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("platelet_inventory_rotation")
    order={(h,d):m.addVar(lb=0,name=f"order[{h},{d}]") for h in data["hospitals"] for d in data["days"]}
    trans={(h,d,a):m.addVar(lb=0,name=f"trans[{h},{d},{a}]") for h in data["hospitals"] for d in data["days"] for a in AGES}
    ending={(h,d,a):m.addVar(lb=0,name=f"end[{h},{d},{a}]") for h in data["hospitals"] for d in data["days"] for a in AGES}
    waste={(h,d):m.addVar(lb=0,name=f"waste[{h},{d}]") for h in data["hospitals"] for d in data["days"]}
    shortage={(h,d):m.addVar(lb=0,name=f"short[{h},{d}]") for h in data["hospitals"] for d in data["days"]}
    for d in data["days"]: m.addCons(quicksum(order[h,d] for h in data["hospitals"]) <= float(data["dayrow"][d]["supplier_capacity_units"]))
    for h,hrow in data["hospitals"].items():
        prev={a:float(data["init"][(h,a)]["initial_units"]) for a in AGES}
        for d in data["days"]:
            dem=data["demand"][(h,d)]; m.addCons(quicksum(trans[h,d,a] for a in AGES)+shortage[h,d]==float(dem["forecast_demand_units"]))
            m.addCons(shortage[h,d] <= (1.0-float(dem["minimum_service_rate"]))*float(dem["forecast_demand_units"]))
            avail={"1":prev["1"]+order[h,d],"2":prev["2"],"3":prev["3"],"4":prev["4"],"5":prev["5"]}
            nextprev={}
            for a in ["1","2","3","4"]:
                m.addCons(ending[h,d,a]+trans[h,d,a]==avail[a]); nextprev[str(int(a)+1)]=ending[h,d,a]
            m.addCons(waste[h,d]+trans[h,d,"5"]==avail["5"]); m.addCons(ending[h,d,"5"]==0.0)
            nextprev["1"]=0.0; prev=nextprev
            m.addCons(quicksum(prev[a] for a in AGES) <= float(hrow["storage_capacity_units"]))
            m.addCons(quicksum(prev[a] for a in AGES) >= float(hrow["minimum_reserve_units"]))
    obj=quicksum(order[h,d]*float(data["hospitals"][h]["order_cost_per_unit"]) + shortage[h,d]*float(data["hospitals"][h]["shortage_penalty_per_unit"]) + waste[h,d]*float(data["dayrow"][d]["waste_penalty_per_unit"]) for h in data["hospitals"] for d in data["days"])
    obj += quicksum(ending[h,d,a]*float(data["hospitals"][h]["holding_cost_per_unit_day"]) for h in data["hospitals"] for d in data["days"] for a in AGES)
    m.setObjective(obj,"minimize"); return m,order,trans,ending,waste,shortage
def write_solution(path,model,order,trans,ending,waste,shortage):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","day","hospital_id","age","value"]); w.writeheader()
        for (h,d),v in sorted(order.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"order","day":d,"hospital_id":h,"age":"","value":f"{val:.10f}"})
        for (h,d,a),v in sorted(trans.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"transfuse","day":d,"hospital_id":h,"age":a,"value":f"{val:.10f}"})
        for (h,d,a),v in sorted(ending.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"ending","day":d,"hospital_id":h,"age":a,"value":f"{val:.10f}"})
        for (h,d),v in sorted(waste.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"waste","day":d,"hospital_id":h,"age":"5","value":f"{val:.10f}"})
        for (h,d),v in sorted(shortage.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"shortage","day":d,"hospital_id":h,"age":"","value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/platelet_inventory_rotation_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,order,trans,ending,waste,shortage=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,order,trans,ending,waste,shortage); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

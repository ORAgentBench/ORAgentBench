#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("vertical_farm_harvest_energy_planning")
    h={(lot,day):m.addVar(lb=0,name=f"h[{lot},{day}]") for (lot,day) in data["opts"]}
    short={(crop,day):m.addVar(lb=0,name=f"short[{crop},{day}]") for (crop,day) in data["demand"]}
    for lot,row in data["lots"].items(): m.addCons(quicksum(h[l,d] for (l,d) in h if l==lot) <= float(row["trays_available"]))
    for room,row in data["rooms"].items():
        for day in data["days"]: m.addCons(quicksum(h[l,d] for (l,d) in h if d==day and data["lots"][l]["room_id"]==room) <= float(row["max_trays_harvested_per_day"]))
    for day,drow in data["days"].items():
        m.addCons(quicksum(h[l,d]*float(data["opts"][(l,d)]["energy_kwh_per_tray"]) for (l,d) in h if d==day) <= float(drow["led_energy_limit_kwh"]))
        m.addCons(quicksum(h[l,d]*float(data["opts"][(l,d)]["labor_hours_per_tray"]) for (l,d) in h if d==day) <= float(drow["harvest_labor_hours"]))
        m.addCons(quicksum(h[l,d]*float(data["opts"][(l,d)]["yield_kg_per_tray"]) for (l,d) in h if d==day) <= float(drow["cooler_capacity_kg"]))
    for (crop,day),dem in data["demand"].items():
        produced=quicksum(h[l,day]*float(data["opts"][(l,day)]["yield_kg_per_tray"]) for l in data["lots"] if data["lots"][l]["crop"]==crop and (l,day) in h)
        m.addCons(produced + short[crop,day] == float(dem["demand_kg"]))
        m.addCons(short[crop,day] <= (1.0-float(dem["minimum_service_rate"]))*float(dem["demand_kg"]))
    obj=quicksum(h[l,d]*(float(data["opts"][(l,d)]["energy_kwh_per_tray"])*float(data["days"][d]["energy_price_per_kwh"])+float(data["opts"][(l,d)]["quality_penalty_per_tray"])) for (l,d) in h)
    obj += quicksum(short[crop,day]*float(dem["shortage_penalty_per_kg"]) for (crop,day),dem in data["demand"].items())
    m.setObjective(obj,"minimize"); return m,h,short
def write_solution(path,model,h,short,data):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","lot_id","crop","day","value"]); w.writeheader()
        for (lot,day),v in sorted(h.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"harvest","lot_id":lot,"crop":data["lots"][lot]["crop"],"day":day,"value":f"{val:.10f}"})
        for (crop,day),v in sorted(short.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"shortage","lot_id":"","crop":crop,"day":day,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/vertical_farm_harvest_energy_planning_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,h,short=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    from evaluate_solution import load_data
    write_solution(a.output,m,h,short,load_data(a.env_dir)); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

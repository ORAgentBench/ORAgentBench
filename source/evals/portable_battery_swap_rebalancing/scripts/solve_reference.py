#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data,ROWS
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("portable_battery_swap_rebalancing")
    v={(rt,k,d):m.addVar(lb=0,name=f"{rt}[{k},{d}]") for rt in ROWS for k in data["kiosks"] for d in data["days"]}
    for d in data["days"]:
        m.addCons(quicksum(v["deliver_charged",k,d] for k in data["kiosks"]) <= float(data["config"]["depot_daily_delivery_pool"]))
        m.addCons(quicksum(v["pickup_depleted",k,d] for k in data["kiosks"]) <= float(data["config"]["depot_daily_pickup_pool"]))
    for k,row in data["kiosks"].items():
        prev_c=float(row["initial_charged"]); prev_d=float(row["initial_depleted"])
        for d in data["days"]:
            dem=data["demand"][(k,d)]; lim=data["limits"][(k,d)]; demand=float(dem["forecast_swaps"])
            served=demand-v["unmet",k,d]
            m.addCons(v["unmet",k,d] <= (1.0-float(dem["minimum_service_rate"]))*demand)
            m.addCons(v["deliver_charged",k,d] <= float(lim["delivery_limit"])); m.addCons(v["pickup_depleted",k,d] <= float(lim["pickup_limit"]))
            m.addCons(v["charge_onsite",k,d] <= float(row["charger_slots"]))
            m.addCons(v["charge_onsite",k,d]*float(row["energy_kwh_per_charge"]) <= float(lim["energy_limit_kwh"]))
            m.addCons(v["charged_inventory",k,d] == prev_c + v["deliver_charged",k,d] + v["charge_onsite",k,d] - served)
            m.addCons(v["depleted_inventory",k,d] == prev_d + served - v["pickup_depleted",k,d] - v["charge_onsite",k,d])
            m.addCons(v["charged_inventory",k,d] <= float(row["charged_capacity"])); m.addCons(v["depleted_inventory",k,d] <= float(row["depleted_capacity"]))
            prev_c=v["charged_inventory",k,d]; prev_d=v["depleted_inventory",k,d]
    obj=[]
    for k,row in data["kiosks"].items():
        lane=data["lanes"][k]
        for d in data["days"]:
            energy=v["charge_onsite",k,d]*float(row["energy_kwh_per_charge"])
            obj.append(v["deliver_charged",k,d]*float(lane["delivery_cost_per_battery"]))
            obj.append(v["pickup_depleted",k,d]*float(lane["pickup_cost_per_battery"]))
            obj.append(energy*float(data["dayrow"][d]["electricity_price_per_kwh"]))
            obj.append((v["charged_inventory",k,d]+0.35*v["depleted_inventory",k,d])*float(row["holding_cost_per_battery"]))
            obj.append(v["unmet",k,d]*float(data["demand"][(k,d)]["unmet_penalty_per_swap"]))
    m.setObjective(quicksum(obj),"minimize"); return m,v
def write_solution(path,model,v):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","day","kiosk_id","value"]); w.writeheader()
        for (rt,k,d),var in sorted(v.items()):
            val=model.getVal(var)
            if val>1e-7 or rt in {"charged_inventory","depleted_inventory"}: w.writerow({"row_type":rt,"day":d,"kiosk_id":k,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/portable_battery_swap_rebalancing_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,v=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,v); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

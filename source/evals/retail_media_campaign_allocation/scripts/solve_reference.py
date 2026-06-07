#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("retail_media_campaign_allocation")
    x={(c,ch,d):m.addVar(lb=0,name=f"x[{c},{ch},{d}]") for (c,ch) in data["elig"] for d in data["days"]}
    for ch,row in data["channels"].items():
        for d in data["days"]: m.addCons(quicksum(x[c,ch,d] for c in data["campaigns"] if (c,ch,d) in x) <= float(row["daily_impression_capacity"]))
    for c,row in data["campaigns"].items():
        total=quicksum(x[c,ch,d] for ch in data["channels"] for d in data["days"] if (c,ch,d) in x)
        m.addCons(total >= float(row["min_impressions"])); m.addCons(total <= float(row["max_impressions"]))
        spend=quicksum(x[c,ch,d]/1000.0*float(data["elig"][(c,ch)]["cpm_cost"]) for ch in data["channels"] for d in data["days"] if (c,ch,d) in x)
        m.addCons(spend <= float(row["budget"]))
        for ch in data["channels"]:
            if (c,ch) in data["elig"]:
                m.addCons(quicksum(x[c,ch,d] for d in data["days"]) <= float(data["elig"][(c,ch)]["max_share"]) * total)
    profit=quicksum(v/1000.0*(float(data["elig"][(c,ch)]["expected_value_per_thousand"])-float(data["elig"][(c,ch)]["cpm_cost"])) for (c,ch,d),v in x.items())
    m.setObjective(profit,"maximize"); return m,x
def write_solution(path,model,x):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["campaign_id","channel_id","day","impressions"]); w.writeheader()
        for (c,ch,d),v in sorted(x.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"campaign_id":c,"channel_id":ch,"day":d,"impressions":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/retail_media_campaign_allocation_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,x=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,x); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_profit":ev["profit"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

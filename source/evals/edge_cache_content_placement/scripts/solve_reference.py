#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json
from pathlib import Path
from pyscipopt import Model,quicksum
from evaluate_solution import DEFAULT_ENV_DIR,evaluate,load_data
def build_model(env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); m=Model("edge_cache_content_placement")
    cache={(s,c):m.addVar(vtype="B",name=f"cache[{s},{c}]") for s in data["sites"] for c in data["contents"]}
    serve={(s,d):m.addVar(lb=0,name=f"serve[{s},{d}]") for (d,s) in data["elig"]}
    origin={d:m.addVar(lb=0,name=f"origin[{d}]") for d in data["demand"]}
    for s,row in data["sites"].items():
        m.addCons(quicksum(float(data["contents"][c]["size_gb"])*cache[s,c] for c in data["contents"]) <= float(row["cache_capacity_gb"]))
        for c,crow in data["contents"].items():
            if int(crow["freshness_tier"]) > int(row["max_freshness_tier_supported"]):
                m.addCons(cache[s,c] == 0)
    for d,row in data["demand"].items():
        req=float(row["request_gb"]); c=row["content_id"]
        m.addCons(quicksum(serve[s,d] for s in data["sites"] if (s,d) in serve) + origin[d] == req)
        m.addCons(quicksum(serve[s,d] for s in data["sites"] if (s,d) in serve) >= float(row["minimum_edge_service_rate"])*req)
        for s in data["sites"]:
            if (s,d) in serve: m.addCons(serve[s,d] <= req*cache[s,c])
    obj=quicksum(float(data["sites"][s]["storage_cost_per_gb"])*float(data["contents"][c]["size_gb"])*cache[s,c] for (s,c) in cache)
    obj += quicksum(origin[d]*(float(data["contents"][data["demand"][d]["content_id"]]["origin_cost_per_gb"])+float(data["config"]["backhaul_latency_penalty_per_gb"])) for d in origin)
    obj += quicksum(serve[s,d]*(float(data["elig"][(d,s)]["serve_cost_per_gb"])+float(data["elig"][(d,s)]["latency_ms"])*float(data["demand"][d]["latency_weight"])*0.0007) for (s,d) in serve)
    m.setObjective(obj,"minimize"); return m,cache,serve,origin
def write_solution(path,model,cache,serve,origin):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=["row_type","site_id","content_id","demand_id","value"]); w.writeheader()
        for (s,c),v in sorted(cache.items()):
            if model.getVal(v)>0.5: w.writerow({"row_type":"cache","site_id":s,"content_id":c,"demand_id":"","value":"1"})
        for (s,d),v in sorted(serve.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"serve","site_id":s,"content_id":"","demand_id":d,"value":f"{val:.10f}"})
        for d,v in sorted(origin.items()):
            val=model.getVal(v)
            if val>1e-7: w.writerow({"row_type":"origin","site_id":"","content_id":"","demand_id":d,"value":f"{val:.10f}"})
def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); p.add_argument("--output",default=Path("/private/tmp/edge_cache_content_placement_solution.csv"),type=Path); p.add_argument("--time-limit",default=300.0,type=float); p.add_argument("--mip-gap",default=0.0005,type=float); p.add_argument("--quiet",action="store_true")
    a=p.parse_args(); m,cache,serve,origin=build_model(a.env_dir); m.setParam("limits/time",a.time_limit); m.setParam("limits/gap",a.mip_gap)
    if a.quiet: m.setParam("display/verblevel",0)
    m.optimize()
    if m.getNSols()==0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output,m,cache,serve,origin); ev=evaluate(a.output,a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev,indent=2,sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]},indent=2,sort_keys=True))
if __name__=="__main__": main()

#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data

def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir); cfg = data["config"]; m = Model("circular_packaging_replenishment")
    clean = {(s,h,d): m.addVar(lb=0, name=f"clean[{s},{h},{d}]") for (s,h) in data["lanes"] for d in data["days"]}
    dirty = {(s,h,d): m.addVar(lb=0, name=f"dirty[{s},{h},{d}]") for (s,h) in data["lanes"] for d in data["days"]}
    wash = {(h,d): m.addVar(lb=0, name=f"wash[{h},{d}]") for h in data["hubs"] for d in data["days"]}
    unmet = {(s,d): m.addVar(lb=0, name=f"unmet[{s},{d}]") for s in data["stores"] for d in data["days"]}
    sinv = {(s,d): m.addVar(lb=0, name=f"sinv[{s},{d}]") for s in data["stores"] for d in data["days"]}
    hclean = {(h,d): m.addVar(lb=0, name=f"hclean[{h},{d}]") for h in data["hubs"] for d in data["days"]}
    hdirty = {(h,d): m.addVar(lb=0, name=f"hdirty[{h},{d}]") for h in data["hubs"] for d in data["days"]}
    for d in data["days"]:
        for (s,h), lane in data["lanes"].items():
            m.addCons(clean[s,h,d] <= float(lane["clean_lane_capacity"]))
            m.addCons(dirty[s,h,d] <= float(lane["dirty_lane_capacity"]))
        for s,row in data["stores"].items():
            dem = data["demand"][s,d]; served = dem - unmet[s,d]
            prev = float(row["initial_clean_inventory"]) if d == data["days"][0] else sinv[s, data["days"][data["days"].index(d)-1]]
            m.addCons(sinv[s,d] == prev + quicksum(clean[s,h,d] for h in data["hubs"] if (s,h) in data["lanes"]) - served)
            m.addCons(sinv[s,d] <= float(row["storage_capacity"]))
            m.addCons(unmet[s,d] <= (1.0 - float(row["minimum_service_rate"])) * dem)
            m.addCons(quicksum(dirty[s,h,d] for h in data["hubs"] if (s,h) in data["lanes"]) == float(row["return_rate"]) * served)
        for h,row in data["hubs"].items():
            prev_c = float(row["initial_clean"]) if d == data["days"][0] else hclean[h, data["days"][data["days"].index(d)-1]]
            prev_d = float(row["initial_dirty"]) if d == data["days"][0] else hdirty[h, data["days"][data["days"].index(d)-1]]
            m.addCons(wash[h,d] <= float(row["daily_wash_capacity"]))
            m.addCons(wash[h,d] <= prev_d)
            m.addCons(hclean[h,d] == prev_c + wash[h,d] - quicksum(clean[s,h,d] for s in data["stores"] if (s,h) in data["lanes"]))
            m.addCons(hdirty[h,d] == prev_d + quicksum(dirty[s,h,d] for s in data["stores"] if (s,h) in data["lanes"]) - wash[h,d])
    terms = []
    for (s,h,d), var in clean.items():
        terms.append(float(data["lanes"][(s,h)]["clean_ship_cost"]) * var)
    for (s,h,d), var in dirty.items():
        terms.append(float(data["lanes"][(s,h)]["dirty_return_cost"]) * var)
    for (h,d), var in wash.items():
        terms.append(float(cfg["wash_cost_per_pack"]) * var)
    for (s,d), var in unmet.items():
        terms.append(float(cfg["lost_order_penalty"]) * var)
    for (s,d), var in sinv.items(): terms.append(float(cfg["clean_inventory_holding_cost"]) * var)
    for (h,d), var in hclean.items(): terms.append(float(cfg["hub_inventory_holding_cost"]) * var)
    for (h,d), var in hdirty.items(): terms.append(float(cfg["dirty_inventory_holding_cost"]) * var)
    m.setObjective(quicksum(terms), "minimize")
    return m, clean, dirty, wash, unmet

def write_solution(path: Path, model: Model, clean, dirty, wash, unmet):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["row_type","day","store_id","hub_id","value"]); w.writeheader()
        def emit(rt, day, store, hub, val):
            if val > 1e-7: w.writerow({"row_type":rt,"day":day,"store_id":store,"hub_id":hub,"value":f"{val:.10f}"})
        for (s,h,d), v in sorted(clean.items()): emit("clean_shipment", d, s, h, model.getVal(v))
        for (s,h,d), v in sorted(dirty.items()): emit("dirty_return", d, s, h, model.getVal(v))
        for (h,d), v in sorted(wash.items()): emit("wash", d, "", h, model.getVal(v))
        for (s,d), v in sorted(unmet.items()): emit("unmet", d, s, "", model.getVal(v))

def main():
    p=argparse.ArgumentParser(); p.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path); p.add_argument("--output", default=Path("/private/tmp/circular_packaging_replenishment_solution.csv"), type=Path); p.add_argument("--time-limit", default=300.0, type=float); p.add_argument("--mip-gap", default=0.0005, type=float); p.add_argument("--quiet", action="store_true")
    a=p.parse_args(); m,clean,dirty,wash,unmet=build_model(a.env_dir); m.setParam("limits/time", a.time_limit); m.setParam("limits/gap", a.mip_gap)
    if a.quiet: m.setParam("display/verblevel", 0)
    m.optimize()
    if m.getNSols() == 0: raise RuntimeError(f"No solution found; status={m.getStatus()}")
    write_solution(a.output, m, clean, dirty, wash, unmet); ev=evaluate(a.output, a.env_dir)
    if not ev["feasible"]: raise RuntimeError(json.dumps(ev, indent=2, sort_keys=True))
    print(json.dumps({"status":str(m.getStatus()),"objective":m.getObjVal(),"best_bound":m.getDualbound(),"mip_gap":m.getGap(),"solution":str(a.output),"evaluation_objective":ev["objective"]}, indent=2, sort_keys=True))
if __name__ == "__main__": main()

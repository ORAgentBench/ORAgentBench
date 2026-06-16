#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from pathlib import Path
ENV_NAME = "autonomous_lab_courier_tsptw"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["route_order","stop_id","arrival_min","departure_min"]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"
    cfg=json.loads((d/"config.json").read_text())
    stops={r["stop_id"]:r for r in read_csv(d/"stops.csv")}
    travel={(r["from_stop_id"],r["to_stop_id"]):r for r in read_csv(d/"travel_times.csv")}
    return {"config":cfg,"stops":stops,"travel":travel}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); cfg=data["config"]; tol=float(cfg.get("feasibility_tolerance",1e-5)); depot=cfg["depot_stop_id"]; errors=[]; rows=[]
    required=[sid for sid in data["stops"] if sid != depot]
    try:
        with solution_path.open(newline="",encoding="utf-8") as f:
            reader=csv.DictReader(f)
            if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
            seen_orders=set(); seen_stops=set()
            for line,row in enumerate(reader,start=2):
                try: order=int(row["route_order"])
                except ValueError: errors.append(f"Line {line}: route_order must be integer"); continue
                sid=row["stop_id"].strip()
                try: arr=float(row["arrival_min"]); dep=float(row["departure_min"])
                except ValueError: errors.append(f"Line {line}: arrival/departure must be numeric"); continue
                if not math.isfinite(arr) or not math.isfinite(dep): errors.append(f"Line {line}: arrival/departure must be finite"); continue
                if order in seen_orders: errors.append(f"Line {line}: duplicate route_order {order}")
                seen_orders.add(order)
                if sid == depot: errors.append(f"Line {line}: depot must not be submitted as a visit")
                if sid not in data["stops"]: errors.append(f"Line {line}: unknown stop {sid}"); continue
                if sid in seen_stops: errors.append(f"Line {line}: duplicate stop {sid}")
                seen_stops.add(sid); rows.append((order,sid,arr,dep,line))
    except FileNotFoundError:
        return {"environment":ENV_NAME,"feasible":False,"errors":["solution file not found"],"error_count":1}
    if set(s for _,s,_,_,_ in rows) != set(required):
        missing=sorted(set(required)-set(s for _,s,_,_,_ in rows)); extra=sorted(set(s for _,s,_,_,_ in rows)-set(required))
        if missing: errors.append(f"missing stops: {missing[:20]}")
        if extra: errors.append(f"unexpected stops: {extra[:20]}")
    if sorted(o for o,_,_,_,_ in rows) != list(range(1,len(required)+1)):
        errors.append("route_order values must be consecutive from 1 to the number of non-depot stops")
    rows.sort(key=lambda x:x[0])
    prev=depot; current=float(cfg["start_time_min"]); total_cost=0.0; total_travel=0.0; total_wait=0.0
    for order,sid,arr,dep,line in rows:
        tr=data["travel"].get((prev,sid))
        if tr is None: errors.append(f"Line {line}: missing travel arc {prev}->{sid}"); continue
        travel_min=float(tr["travel_min"]); travel_cost=float(tr["travel_cost"]); total_travel += travel_min; total_cost += travel_cost
        earliest_possible=current+travel_min
        if arr + tol < earliest_possible: errors.append(f"Line {line}: arrival before travel from {prev} allows")
        stop=data["stops"][sid]; early=float(stop["earliest_min"]); late=float(stop["latest_min"]); service=float(stop["service_min"])
        if arr + tol < early or arr - tol > late: errors.append(f"Line {line}: arrival outside time window for {sid}")
        if dep + tol < arr + service: errors.append(f"Line {line}: departure before service completes at {sid}")
        total_wait += max(0.0, arr-earliest_possible)
        current=dep; prev=sid
    if rows:
        tr=data["travel"].get((prev,depot))
        if tr is None: errors.append(f"missing return arc {prev}->{depot}")
        else:
            total_travel += float(tr["travel_min"]); total_cost += float(tr["travel_cost"])
            if current + float(tr["travel_min"]) > float(cfg["return_deadline_min"]) + tol: errors.append("return deadline exceeded")
    return {"environment":ENV_NAME,"feasible":len(errors)==0,"total_cost":total_cost,"total_travel_min":total_travel,"total_wait_min":total_wait,"visited_stops":len(rows),"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

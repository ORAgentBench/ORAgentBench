#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "shared_drone_base_delivery_assignment"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","base_id","zone_id","value"]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"bases":{r["base_id"]:r for r in read_csv(d/"bases.csv")},"zones":{r["zone_id"]:r for r in read_csv(d/"demand_zones.csv")},"arcs":{(r["zone_id"],r["base_id"]):r for r in read_csv(d/"base_zone_arcs.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; openv=defaultdict(float); batt=defaultdict(float); assign=defaultdict(float); unmet=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            try: val=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value is not numeric"); continue
            if val < -tol: errors.append(f"Line {line}: negative value"); continue
            rt,b,z=row["row_type"].strip(),row["base_id"].strip(),row["zone_id"].strip()
            if rt=="open":
                if b not in data["bases"] or z: errors.append(f"Line {line}: invalid open row"); continue
                openv[b]+=val
            elif rt=="battery":
                if b not in data["bases"] or z: errors.append(f"Line {line}: invalid battery row"); continue
                batt[b]+=val
            elif rt=="assignment":
                if (z,b) not in data["arcs"]: errors.append(f"Line {line}: invalid assignment arc"); continue
                assign[z,b]+=val
            elif rt=="unmet":
                if b or z not in data["zones"]: errors.append(f"Line {line}: invalid unmet row"); continue
                unmet[z]+=val
            else: errors.append(f"Line {line}: unknown row_type {rt}")
    objective=0.0
    for b,row in data["bases"].items():
        if openv[b] < -tol or openv[b] > 1+tol or abs(openv[b]-round(openv[b]))>tol: errors.append(f"open[{b}] must be binary")
        if batt[b] > float(row["battery_slots"])*openv[b] + tol: errors.append(f"battery slots exceeded for {b}")
        if abs(batt[b]-round(batt[b]))>tol: errors.append(f"battery[{b}] must be integer")
        flow=sum(assign[z,b] for z in data["zones"] if (z,b) in data["arcs"])
        sorties=sum(assign[z,b]/float(data["arcs"][(z,b)]["max_payload_packages"]) for z in data["zones"] if (z,b) in data["arcs"])
        hours=sum(assign[z,b]/float(data["arcs"][(z,b)]["max_payload_packages"])*float(data["arcs"][(z,b)]["flight_minutes"])/60.0 for z in data["zones"] if (z,b) in data["arcs"])
        if flow > 100000*openv[b] + tol: errors.append(f"{b} serves packages while closed")
        if sorties > float(row["daily_sortie_capacity"])*openv[b] + tol: errors.append(f"sortie capacity exceeded for {b}")
        if hours > float(row["pilot_shift_hours"])*openv[b] + tol: errors.append(f"pilot hours exceeded for {b}")
        if sorties > 6.0*batt[b] + tol: errors.append(f"battery turnover exceeded for {b}")
        objective += float(row["open_cost"])*openv[b] + float(data["config"]["battery_lease_cost"])*batt[b]
    for z,row in data["zones"].items():
        demand=float(row["packages"]); served=sum(assign[z,b] for b in data["bases"] if (z,b) in data["arcs"])
        if served + unmet[z] < demand - tol or served + unmet[z] > demand + tol: errors.append(f"demand balance failed for {z}")
        if unmet[z] > (1.0-float(row["minimum_service_rate"]))*demand + tol: errors.append(f"service target missed for {z}")
        objective += unmet[z]*float(data["config"]["unserved_penalty_per_package"])
    for (z,b),val in assign.items(): objective += val*float(data["arcs"][(z,b)]["cost_per_package"])
    return {"environment":ENV_NAME,"feasible":len(errors)==0,"objective":objective,"total_cost":objective,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

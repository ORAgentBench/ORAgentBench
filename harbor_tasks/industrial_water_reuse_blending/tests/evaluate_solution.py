#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "industrial_water_reuse_blending"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","source_id","user_id","value"]; QUALS=[("tds_mg_l","max_tds_mg_l"),("nitrogen_mg_l","max_nitrogen_mg_l"),("hardness_mg_l","max_hardness_mg_l")]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"sources":{r["source_id"]:r for r in read_csv(d/"reuse_sources.csv")},"users":{r["user_id"]:r for r in read_csv(d/"water_users.csv")},"lanes":{(r["source_id"],r["user_id"]):r for r in read_csv(d/"source_user_lanes.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); flow=defaultdict(float); short=defaultdict(float); errors=[]
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value is not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            rt,s,u=row["row_type"].strip(),row["source_id"].strip(),row["user_id"].strip()
            if rt=="flow":
                if (s,u) not in data["lanes"]: errors.append(f"Line {line}: invalid lane"); continue
                flow[s,u]+=v
            elif rt=="shortfall":
                if s or u not in data["users"]: errors.append(f"Line {line}: invalid shortfall row"); continue
                short[u]+=v
            else: errors.append(f"Line {line}: unknown row_type {rt}")
    objective=0.0
    for s,row in data["sources"].items():
        used=sum(flow[s,u] for u in data["users"] if (s,u) in data["lanes"])
        if used > float(row["available_m3"]) + tol: errors.append(f"source availability exceeded for {s}")
        objective += used*float(row["base_cost_per_m3"])
    for (s,u),lane in data["lanes"].items():
        if flow[s,u] > float(lane["lane_capacity_m3"]) + tol: errors.append(f"lane capacity exceeded for {s},{u}")
        objective += flow[s,u]*float(lane["transfer_cost_per_m3"])
    for u,row in data["users"].items():
        delivered=sum(flow[s,u] for s in data["sources"] if (s,u) in data["lanes"])
        demand=float(row["demand_m3"])
        if abs(delivered + short[u] - demand) > 1e-4*max(1.0,demand): errors.append(f"demand balance failed for {u}")
        if short[u] > (1.0-float(row["minimum_service_rate"]))*demand + tol: errors.append(f"service floor missed for {u}")
        for q,maxq in QUALS:
            lhs=sum(float(data["sources"][s][q])*flow[s,u] for s in data["sources"] if (s,u) in data["lanes"])
            if lhs > float(row[maxq])*delivered + 1e-4*max(1.0,delivered): errors.append(f"quality limit {q} failed for {u}")
        objective += short[u]*float(data["config"]["shortfall_penalty_per_m3"])
    return {"environment":ENV_NAME,"feasible":len(errors)==0,"objective":objective,"total_cost":objective,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

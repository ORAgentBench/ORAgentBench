#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "smart_building_demand_response_dispatch"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","zone_id","period","value"]
def read_csv(p):
    with p.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"zones":{r["zone_id"]:r for r in read_csv(d/"zones.csv")},"periods":{r["period"]:r for r in read_csv(d/"periods.csv")},"loads":{(r["zone_id"],r["period"]):r for r in read_csv(d/"zone_period_load.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; x=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); z=row["zone_id"].strip(); p=row["period"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            if rt in {"shed","rebound"}:
                if (z,p) not in data["loads"]: errors.append(f"Line {line}: invalid zone-period"); continue
                x[rt,z,p]+=v
            elif rt=="unmet_request":
                if p not in data["periods"]: errors.append(f"Line {line}: invalid period"); continue
                x[rt,"",p]+=v
            else: errors.append(f"Line {line}: unknown row_type {rt}")
    obj=0.0
    for p,prow in data["periods"].items():
        shed=sum(x["shed",z,p] for z in data["zones"]); unmet=x["unmet_request","",p]
        if shed + unmet + tol < float(prow["event_request_kw"]): errors.append(f"{p} misses grid request")
        obj += unmet*float(data["config"]["unmet_request_penalty_per_kw"])
        for z in data["zones"]: obj += x["rebound",z,p]*float(prow["energy_price_per_kwh"])
    periods=sorted(data["periods"], key=lambda p:int(data["periods"][p]["period_index"]))
    for z,zrow in data["zones"].items():
        comfort=0.0; total_shed=0.0; total_rebound=0.0
        cumulative_shed=0.0; cumulative_rebound=0.0
        for p in periods:
            row=data["loads"][(z,p)]; shed=x["shed",z,p]; rebound=x["rebound",z,p]
            if shed > float(row["max_shed_kw"]) + tol: errors.append(f"{z},{p} exceeds max shed")
            if rebound > float(row["max_rebound_kw"]) + tol: errors.append(f"{z},{p} exceeds max rebound")
            if float(row["baseline_kw"]) - shed < float(row["critical_min_kw"]) - tol: errors.append(f"{z},{p} violates critical minimum")
            cumulative_rebound += rebound
            if cumulative_rebound > float(zrow["rebound_factor"])*cumulative_shed + tol:
                errors.append(f"{z},{p} schedules rebound before sufficient prior shed")
            cumulative_shed += shed
            comfort += shed*int(row["occupied"])/float(zrow["thermal_mass_score"])
            total_shed += shed; total_rebound += rebound
            obj += shed*float(zrow["shed_penalty_per_kw"])
        if comfort > float(zrow["comfort_budget_degree_hr"]) + tol: errors.append(f"{z} exceeds comfort budget")
        if abs(total_rebound - float(zrow["rebound_factor"])*total_shed) > tol: errors.append(f"{z} rebound balance fails")
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

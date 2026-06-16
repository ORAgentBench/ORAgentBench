#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "curbside_delivery_slot_coordination"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","job_id","curb_id","slot_id","value"]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"
    return {"config":json.loads((d/"config.json").read_text()),"curbs":{r["curb_id"]:r for r in read_csv(d/"curbs.csv")},"slots":{r["slot_id"]:r for r in read_csv(d/"slots.csv")},"cap":{(r["curb_id"],r["slot_id"]):r for r in read_csv(d/"curb_slot_capacity.csv")},"jobs":{r["job_id"]:r for r in read_csv(d/"delivery_jobs.csv")},"elig":{(r["job_id"],r["curb_id"]):r for r in read_csv(d/"job_curb_eligibility.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; y=defaultdict(float); un=defaultdict(float)
    slot_index={s:int(r["slot_index"]) for s,r in data["slots"].items()}
    try:
        f=solution_path.open(newline="",encoding="utf-8")
    except OSError as exc:
        return {"environment":ENV_NAME,"feasible":False,"errors":[str(exc)],"error_count":1}
    with f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); j=row["job_id"].strip(); c=row["curb_id"].strip(); s=row["slot_id"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            if rt=="assignment":
                if j not in data["jobs"] or c not in data["curbs"] or s not in data["slots"]: errors.append(f"Line {line}: invalid assignment id"); continue
                y[j,c,s]+=v
            elif rt=="unserved":
                if j not in data["jobs"]: errors.append(f"Line {line}: invalid unserved job"); continue
                un[j]+=v
            else:
                errors.append(f"Line {line}: unknown row_type {rt}")
    obj=0.0
    for j,row in data["jobs"].items():
        total=sum(v for (jj,_,_),v in y.items() if jj==j)+un[j]
        if abs(total-1.0)>1e-5: errors.append(f"{j} must have exactly one assignment or unserved marker")
        if un[j]>tol: obj += un[j]*float(row["unserved_penalty"])*float(row["priority_weight"])
    for (j,c,s),v in y.items():
        job=data["jobs"][j]; curb=data["curbs"][c]; e=data["elig"].get((j,c))
        if e is None: errors.append(f"{j} is not eligible for {c}"); continue
        if int(job["temperature_control"]) and int(e["temperature_ok"])!=1: errors.append(f"{j} requires refrigerated-compatible curb {c}")
        if not (slot_index[job["earliest_slot"]] <= slot_index[s] <= slot_index[job["latest_slot"]]): errors.append(f"{j} assigned outside time window")
        obj += v*(float(e["handling_cost"]) + float(e["walk_minutes"])*float(job["packages"])*float(data["config"]["walk_cost_per_package_minute"]) + float(data["slots"][s]["congestion_multiplier"])*float(job["dwell_minutes"])*0.18 + float(curb["permit_cost_per_visit"]))
        obj += v*max(0,slot_index[s]-slot_index[job["earliest_slot"]])*float(job["priority_weight"])*float(data["config"]["lateness_cost_per_priority_slot"])
    for c,curb in data["curbs"].items():
        visits=sum(v for (j,cc,s),v in y.items() if cc==c)
        if visits > float(curb["daily_visit_limit"]) + tol: errors.append(f"{c} exceeds daily visit limit")
        for s in data["slots"]:
            used=sum(float(data["jobs"][j]["dwell_minutes"])*v for (j,cc,ss),v in y.items() if cc==c and ss==s)
            if used > float(data["cap"][(c,s)]["capacity_minutes"]) + tol: errors.append(f"{c},{s} exceeds loading-minute capacity")
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

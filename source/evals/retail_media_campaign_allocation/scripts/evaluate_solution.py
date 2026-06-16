#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "retail_media_campaign_allocation"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["campaign_id","channel_id","day","impressions"]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"days":[r["day"] for r in read_csv(d/"days.csv")],"channels":{r["channel_id"]:r for r in read_csv(d/"channels.csv")},"campaigns":{r["campaign_id"]:r for r in read_csv(d/"campaigns.csv")},"elig":{(r["campaign_id"],r["channel_id"]):r for r in read_csv(d/"campaign_channel_eligibility.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; x=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            try: val=float(row["impressions"])
            except ValueError: errors.append(f"Line {line}: impressions not numeric"); continue
            if not math.isfinite(val): errors.append(f"Line {line}: impressions must be finite"); continue
            if val < -tol: errors.append(f"Line {line}: negative impressions"); continue
            c,ch,d=row["campaign_id"].strip(),row["channel_id"].strip(),row["day"].strip()
            if (c,ch) not in data["elig"] or d not in data["days"]: errors.append(f"Line {line}: invalid campaign/channel/day"); continue
            x[c,ch,d]+=val
    profit=0.0
    for ch,row in data["channels"].items():
        for d in data["days"]:
            used=sum(x[c,ch,d] for c in data["campaigns"] if (c,ch) in data["elig"])
            if used > float(row["daily_impression_capacity"]) + tol: errors.append(f"capacity exceeded for {ch},{d}")
    for c,row in data["campaigns"].items():
        total=sum(x[c,ch,d] for ch in data["channels"] for d in data["days"] if (c,ch) in data["elig"])
        if total + tol < float(row["min_impressions"]): errors.append(f"{c} misses minimum impressions")
        if total > float(row["max_impressions"]) + tol: errors.append(f"{c} exceeds maximum impressions")
        spend=0.0
        for ch in data["channels"]:
            if (c,ch) not in data["elig"]: continue
            by_ch=sum(x[c,ch,d] for d in data["days"])
            e=data["elig"][(c,ch)]
            if by_ch > float(e["max_share"])*total + tol: errors.append(f"{c} exceeds channel share on {ch}")
            spend += by_ch/1000.0*float(e["cpm_cost"])
            profit += by_ch/1000.0*(float(e["expected_value_per_thousand"])-float(e["cpm_cost"]))
        if spend > float(row["budget"]) + tol: errors.append(f"{c} exceeds budget")
    return {"environment":ENV_NAME,"feasible":len(errors)==0,"profit":profit,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

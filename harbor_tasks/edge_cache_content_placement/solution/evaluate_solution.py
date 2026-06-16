#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "edge_cache_content_placement"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","site_id","content_id","demand_id","value"]
def read_csv(p):
    with p.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"sites":{r["site_id"]:r for r in read_csv(d/"edge_sites.csv")},"contents":{r["content_id"]:r for r in read_csv(d/"contents.csv")},"demand":{r["demand_id"]:r for r in read_csv(d/"demand.csv")},"elig":{(r["demand_id"],r["site_id"]):r for r in read_csv(d/"demand_site_eligibility.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; cache=defaultdict(float); serve=defaultdict(float); origin=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); s=row["site_id"].strip(); c=row["content_id"].strip(); d=row["demand_id"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            if rt=="cache":
                if s not in data["sites"] or c not in data["contents"]: errors.append(f"Line {line}: invalid cache key"); continue
                cache[s,c]+=v
            elif rt=="serve":
                if (d,s) not in data["elig"]: errors.append(f"Line {line}: invalid serve key"); continue
                serve[s,d]+=v
            elif rt=="origin":
                if d not in data["demand"]: errors.append(f"Line {line}: invalid origin demand"); continue
                origin[d]+=v
            else: errors.append(f"Line {line}: unknown row_type {rt}")
    obj=0.0
    for (s,c),v in cache.items():
        if v > 1 + tol: errors.append(f"{s},{c} cache value exceeds 1")
        if int(data["contents"][c]["freshness_tier"]) > int(data["sites"][s]["max_freshness_tier_supported"]):
            errors.append(f"{s} does not support freshness tier for {c}")
        obj += float(data["sites"][s]["storage_cost_per_gb"])*float(data["contents"][c]["size_gb"])*v
    for s,row in data["sites"].items():
        used=sum(float(data["contents"][c]["size_gb"])*cache[s,c] for c in data["contents"])
        if used > float(row["cache_capacity_gb"]) + tol: errors.append(f"{s} exceeds cache capacity")
        fetched=sum(origin[d] for d,r in data["demand"].items() if any((d,s2) in data["elig"] and s2==s for s2 in data["sites"]))
        if fetched > float(row["max_origin_fetch_gb"]) + 1e9: pass
    for d,row in data["demand"].items():
        total=sum(serve[s,d] for s in data["sites"]) + origin[d]; req=float(row["request_gb"])
        if abs(total-req)>1e-4: errors.append(f"{d} demand balance fails")
        if sum(serve[s,d] for s in data["sites"]) + tol < float(row["minimum_edge_service_rate"])*req: errors.append(f"{d} misses edge service floor")
        obj += origin[d]*(float(data["contents"][row["content_id"]]["origin_cost_per_gb"])+float(data["config"]["backhaul_latency_penalty_per_gb"]))
        for s in data["sites"]:
            q=serve[s,d]
            if q<=tol: continue
            c=row["content_id"]
            if cache[s,c] < 1 - 1e-5: errors.append(f"{d} served from {s} without cached {c}")
            e=data["elig"].get((d,s))
            if e is None: errors.append(f"{d} not eligible for {s}"); continue
            obj += q*(float(e["serve_cost_per_gb"])+float(e["latency_ms"])*float(row["latency_weight"])*0.0007)
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

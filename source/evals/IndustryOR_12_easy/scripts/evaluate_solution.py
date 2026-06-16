#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "IndustryOR_12_easy"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
SOLUTION_COLUMNS=["variable","channel","demand_product","supply_product","quantity"]; VARIABLES={"production","fulfillment","inventory"}
def read_csv(p):
    with p.open(newline="") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"products":{r["product_id"]:r for r in read_csv(d/"products.csv")},"channels":{r["channel_id"]:r for r in read_csv(d/"channels.csv")},"demand":{(r["channel_id"],r["product_id"]):float(r["demand_units"]) for r in read_csv(d/"demand.csv")},"subs":{(r["demand_product_id"],r["supply_product_id"]):r for r in read_csv(d/"substitution_rules.csv")}}
def f(r,k): return float(r[k])
def parse_solution(path,data):
    b={v:defaultdict(float) for v in VARIABLES}; errors=[]; products=set(data["products"]); channels=set(data["channels"])
    with path.open(newline="") as fobj:
        reader=csv.DictReader(fobj)
        if reader.fieldnames!=SOLUTION_COLUMNS: return b,[f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line,row in enumerate(reader,start=2):
            var=row["variable"].strip(); ch=row["channel"].strip(); d=row["demand_product"].strip(); s=row["supply_product"].strip()
            try: q=float(row["quantity"])
            except ValueError: errors.append(f"Line {line}: quantity is not numeric"); continue
            if not math.isfinite(q): errors.append(f"Line {line}: quantity must be finite"); continue
            if var not in VARIABLES or q < -1e-9: errors.append(f"Line {line}: invalid row"); continue
            if abs(q)<=1e-9: continue
            if var=="fulfillment":
                if ch not in channels or d not in products or s not in products: errors.append(f"Line {line}: invalid fulfillment dimensions"); continue
                b[var][(ch,d,s)] += q
            else:
                if ch or d not in products or s: errors.append(f"Line {line}: invalid {var} dimensions"); continue
                b[var][d] += q
    return b,errors
def comp(data,b):
    prod=sum(f(r,"base_variable_cost")*b["production"][p] for p,r in data["products"].items())
    sub=sum(f(data["subs"][(d,s)],"unit_substitution_cost")*b["fulfillment"][(ch,d,s)] for ch in data["channels"] for d,s in data["subs"] if int(float(data["subs"][(d,s)]["allowed"]))==1)
    return {"production_cost":prod,"substitution_cost":sub,"total_cost":prod+sub}
def evaluate(solution_path,env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); b,errors=parse_solution(solution_path,data); tol=float(data["config"]["feasibility_tolerance"])
    if sum(b["production"][p] for p in data["products"]) > float(data["config"]["production_capacity_units"])+tol: errors.append("total production capacity exceeded")
    for p,r in data["products"].items():
        if b["production"][p] > f(r,"max_production")+tol: errors.append(f"production[{p}] exceeds cap")
        used=sum(b["fulfillment"][(ch,d,p)] for ch in data["channels"] for d in data["products"] if int(float(data["subs"][(d,p)]["allowed"]))==1)
        expected=f(r,"initial_inventory")+b["production"][p]-used
        if abs(b["inventory"][p]-expected)>tol: errors.append(f"inventory balance failed for {p}")
        if b["inventory"][p]+tol < f(r,"terminal_min_inventory"): errors.append(f"terminal inventory below target for {p}")
    for ch,p in data["demand"]:
        total=sum(b["fulfillment"][(ch,p,s)] for s in data["products"] if int(float(data["subs"][(p,s)]["allowed"]))==1)
        if abs(total-data["demand"][(ch,p)])>tol: errors.append(f"demand satisfaction failed for {ch},{p}")
    for ch,d,s in b["fulfillment"]:
        if int(float(data["subs"][(d,s)]["allowed"])) != 1 and b["fulfillment"][(ch,d,s)] > tol: errors.append(f"substitution not allowed for {d}->{s}")
    co=comp(data,b); return {"environment":ENV_NAME,"feasible":not errors,"objective":co["total_cost"],"objective_components":co,"errors":errors[:200],"error_count":len(errors)}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--solution",required=True,type=Path); ap.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); ap.add_argument("--summary-only",action="store_true"); args=ap.parse_args()
    r=evaluate(args.solution,args.env_dir)
    if args.summary_only: r={k:r[k] for k in ("feasible","objective","error_count","errors")}
    print(json.dumps(r,indent=2,sort_keys=True)); raise SystemExit(0 if r["feasible"] else 1)
if __name__=="__main__": main()

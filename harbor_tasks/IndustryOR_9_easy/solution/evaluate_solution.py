#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json, math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "IndustryOR_9_easy"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
SOLUTION_COLUMNS = ["variable","product","channel","quantity"]; VARIABLES={"production","outsourcing","sales","inventory"}
def read_csv(p):
    with p.open(newline="") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"products":{r["product_id"]:r for r in read_csv(d/"products.csv")},"channels":{r["channel_id"]:r for r in read_csv(d/"channels.csv")},"demand":{(r["channel_id"],r["product_id"]):float(r["demand_units"]) for r in read_csv(d/"demand.csv")}}
def f(r,k): return float(r[k])
def parse_solution(path,data):
    b={v:defaultdict(float) for v in VARIABLES}; errors=[]; products=set(data["products"]); channels=set(data["channels"])
    with path.open(newline="") as fobj:
        reader=csv.DictReader(fobj)
        if reader.fieldnames != SOLUTION_COLUMNS: return b,[f"Solution columns must be exactly {SOLUTION_COLUMNS}"]
        for line,row in enumerate(reader,start=2):
            var=row["variable"].strip(); product=row["product"].strip(); channel=row["channel"].strip()
            try: qty=float(row["quantity"])
            except ValueError: errors.append(f"Line {line}: quantity is not numeric"); continue
            if not math.isfinite(qty): errors.append(f"Line {line}: quantity must be finite"); continue
            if var not in VARIABLES or product not in products or qty < -1e-9: errors.append(f"Line {line}: invalid row"); continue
            if abs(qty)<=1e-9: continue
            if var=="sales":
                if channel not in channels: errors.append(f"Line {line}: invalid sales channel"); continue
                b[var][(channel,product)] += qty
            else:
                if channel: errors.append(f"Line {line}: channel must be blank for {var}"); continue
                b[var][product] += qty
    return b,errors
def comp(data,b):
    p=data["products"]; c=data["channels"]
    revenue=sum(f(p[prod],"sales_price")*f(c[ch],"price_multiplier")*b["sales"][(ch,prod)] for ch,prod in data["demand"])
    production=sum(f(r,"unit_cost")*b["production"][prod] for prod,r in p.items())
    outsourcing=sum(f(r,"outsource_cost")*b["outsourcing"][prod] for prod,r in p.items())
    holding=sum(f(r,"holding_cost")*b["inventory"][prod] for prod,r in p.items())
    return {"revenue":revenue,"production_cost":production,"outsourcing_cost":outsourcing,"holding":holding,"total_cost":production+outsourcing+holding}
def evaluate(solution_path, env_dir=DEFAULT_ENV_DIR):
    data=load_data(env_dir); b,errors=parse_solution(solution_path,data); tol=float(data["config"]["feasibility_tolerance"])
    labor=sum(f(r,"labor_hours")*b["production"][prod] for prod,r in data["products"].items())
    if labor > float(data["config"]["labor_capacity_hours"])+tol: errors.append("labor capacity exceeded")
    space=0
    for prod,r in data["products"].items():
        if b["production"][prod] > f(r,"max_production")+tol: errors.append(f"production[{prod}] exceeds cap")
        if b["outsourcing"][prod] > f(r,"max_outsource")+tol: errors.append(f"outsourcing[{prod}] exceeds cap")
        sold=sum(b["sales"][(ch,prod)] for ch in data["channels"]); dem=sum(data["demand"][(ch,prod)] for ch in data["channels"])
        if abs(b["inventory"][prod]-(f(r,"initial_inventory")+b["production"][prod]+b["outsourcing"][prod]-sold))>tol: errors.append(f"inventory balance failed for {prod}")
        if sold+tol < f(r,"min_fill_rate")*dem: errors.append(f"fill-rate target failed for {prod}")
        space += f(r,"warehouse_space_units")*b["inventory"][prod]
    if space > float(data["config"]["warehouse_capacity_units"])+tol: errors.append("warehouse capacity exceeded")
    for ch,prod in data["demand"]:
        if b["sales"][(ch,prod)] > data["demand"][(ch,prod)]+tol: errors.append(f"sales[{ch},{prod}] exceeds demand")
    co=comp(data,b); return {"environment":ENV_NAME,"feasible":not errors,"profit":co["revenue"]-co["total_cost"],"objective_components":co,"errors":errors[:200],"error_count":len(errors)}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--solution",required=True,type=Path); ap.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); ap.add_argument("--summary-only",action="store_true"); args=ap.parse_args()
    r=evaluate(args.solution,args.env_dir)
    if args.summary_only: r={k:r[k] for k in ("feasible","profit","error_count","errors")}
    print(json.dumps(r,indent=2,sort_keys=True)); raise SystemExit(0 if r["feasible"] else 1)
if __name__=="__main__": main()

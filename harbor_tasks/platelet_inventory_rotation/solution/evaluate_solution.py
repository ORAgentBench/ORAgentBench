#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "platelet_inventory_rotation"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","day","hospital_id","age","value"]; AGES=["1","2","3","4","5"]
def read_csv(p):
    with p.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"hospitals":{r["hospital_id"]:r for r in read_csv(d/"hospitals.csv")},"days":[r["day"] for r in read_csv(d/"days.csv")],"dayrow":{r["day"]:r for r in read_csv(d/"days.csv")},"demand":{(r["hospital_id"],r["day"]):r for r in read_csv(d/"demand.csv")},"init":{(r["hospital_id"],r["age"]):r for r in read_csv(d/"initial_inventory.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; x=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); d=row["day"].strip(); h=row["hospital_id"].strip(); a=row["age"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            if h not in data["hospitals"] or d not in data["days"]: errors.append(f"Line {line}: invalid hospital/day"); continue
            if rt in {"transfuse","ending","waste"} and a not in AGES: errors.append(f"Line {line}: age required"); continue
            if rt not in {"order","transfuse","ending","waste","shortage"}: errors.append(f"Line {line}: unknown row_type"); continue
            x[rt,h,d,a]+=v
    obj=0.0
    for d in data["days"]:
        orders=sum(x["order",h,d,""] for h in data["hospitals"])
        if orders > float(data["dayrow"][d]["supplier_capacity_units"]) + tol: errors.append(f"{d} exceeds supplier capacity")
    for h,hrow in data["hospitals"].items():
        prev={a:float(data["init"][(h,a)]["initial_units"]) for a in AGES}
        for d in data["days"]:
            demand=float(data["demand"][(h,d)]["forecast_demand_units"]); shortage=x["shortage",h,d,""]
            transf=sum(x["transfuse",h,d,a] for a in AGES)
            if abs(transf + shortage - demand) > 1e-4: errors.append(f"{h},{d} demand balance fails")
            if shortage > (1.0-float(data["demand"][(h,d)]["minimum_service_rate"]))*demand + tol: errors.append(f"{h},{d} misses service floor")
            order=x["order",h,d,""]; available={"1":prev["1"]+order,"2":prev["2"],"3":prev["3"],"4":prev["4"],"5":prev["5"]}
            nextprev={}
            for a in ["1","2","3","4"]:
                end=x["ending",h,d,a]
                if abs(end + x["transfuse",h,d,a] - available[a]) > 1e-4: errors.append(f"{h},{d},age{a} balance fails")
                nextprev[str(int(a)+1)] = end
            if abs(x["waste",h,d,"5"] + x["transfuse",h,d,"5"] - available["5"]) > 1e-4: errors.append(f"{h},{d},age5 balance fails")
            nextprev["1"]=0.0; prev=nextprev
            if sum(prev.values()) > float(hrow["storage_capacity_units"]) + tol: errors.append(f"{h},{d} exceeds storage capacity")
            if sum(prev.values()) + tol < float(hrow["minimum_reserve_units"]): errors.append(f"{h},{d} misses reserve stock")
            obj += order*float(hrow["order_cost_per_unit"]) + shortage*float(hrow["shortage_penalty_per_unit"]) + sum(prev.values())*float(hrow["holding_cost_per_unit_day"]) + x["waste",h,d,"5"]*float(data["dayrow"][d]["waste_penalty_per_unit"])
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

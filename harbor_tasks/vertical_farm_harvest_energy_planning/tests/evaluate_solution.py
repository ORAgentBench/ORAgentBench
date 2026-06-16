#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "vertical_farm_harvest_energy_planning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","lot_id","crop","day","value"]
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"days":{r["day"]:r for r in read_csv(d/"days.csv")},"rooms":{r["room_id"]:r for r in read_csv(d/"rooms.csv")},"lots":{r["lot_id"]:r for r in read_csv(d/"crop_lots.csv")},"opts":{(r["lot_id"],r["day"]):r for r in read_csv(d/"harvest_options.csv")},"demand":{(r["crop"],r["day"]):r for r in read_csv(d/"crop_day_demand.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; h=defaultdict(float); short=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); lot=row["lot_id"].strip(); crop=row["crop"].strip(); day=row["day"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            if rt=="harvest":
                if (lot,day) not in data["opts"] or lot not in data["lots"] or crop!=data["lots"][lot]["crop"]: errors.append(f"Line {line}: invalid harvest option"); continue
                h[lot,day]+=v
            elif rt=="shortage":
                if (crop,day) not in data["demand"]: errors.append(f"Line {line}: invalid shortage key"); continue
                short[crop,day]+=v
            else: errors.append(f"Line {line}: unknown row_type {rt}")
    obj=0.0
    for lot,row in data["lots"].items():
        used=sum(v for (l,_),v in h.items() if l==lot)
        if used > float(row["trays_available"]) + tol: errors.append(f"{lot} exceeds available trays")
    for room,row in data["rooms"].items():
        for day in data["days"]:
            used=sum(v for (l,d),v in h.items() if d==day and data["lots"][l]["room_id"]==room)
            if used > float(row["max_trays_harvested_per_day"]) + tol: errors.append(f"{room},{day} exceeds harvest throughput")
    for day,drow in data["days"].items():
        energy=labor=cooler=0.0
        for (lot,d),v in h.items():
            if d!=day: continue
            opt=data["opts"][(lot,d)]
            kg=v*float(opt["yield_kg_per_tray"]); cooler+=kg; energy+=v*float(opt["energy_kwh_per_tray"]); labor+=v*float(opt["labor_hours_per_tray"])
            obj += energy*0.0 + v*float(opt["quality_penalty_per_tray"])
        if energy > float(drow["led_energy_limit_kwh"]) + tol: errors.append(f"{day} exceeds LED energy limit")
        if labor > float(drow["harvest_labor_hours"]) + tol: errors.append(f"{day} exceeds harvest labor")
        if cooler > float(drow["cooler_capacity_kg"]) + tol: errors.append(f"{day} exceeds cooler capacity")
        obj += energy*float(drow["energy_price_per_kwh"])
    for (crop,day),dem in data["demand"].items():
        produced=sum(h[lot,day]*float(data["opts"][(lot,day)]["yield_kg_per_tray"]) for lot in data["lots"] if data["lots"][lot]["crop"]==crop and (lot,day) in data["opts"])
        demand=float(dem["demand_kg"]); sh=short[crop,day]
        if abs(produced + sh - demand)>1e-4: errors.append(f"{crop},{day} must match demand with shortage")
        if sh > (1.0-float(dem["minimum_service_rate"]))*demand + tol: errors.append(f"{crop},{day} misses service floor")
        obj += sh*float(dem["shortage_penalty_per_kg"])
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

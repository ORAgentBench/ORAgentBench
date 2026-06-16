#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "portable_battery_swap_rebalancing"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","day","kiosk_id","value"]; ROWS={"deliver_charged","pickup_depleted","charge_onsite","charged_inventory","depleted_inventory","unmet"}
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; return {"config":json.loads((d/"config.json").read_text()),"kiosks":{r["kiosk_id"]:r for r in read_csv(d/"kiosks.csv")},"days":[r["day"] for r in read_csv(d/"days.csv")],"dayrow":{r["day"]:r for r in read_csv(d/"days.csv")},"demand":{(r["kiosk_id"],r["day"]):r for r in read_csv(d/"swap_demand.csv")},"limits":{(r["kiosk_id"],r["day"]):r for r in read_csv(d/"kiosk_day_limits.csv")},"lanes":{r["kiosk_id"]:r for r in read_csv(d/"depot_lanes.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); tol=float(data["config"]["feasibility_tolerance"]); errors=[]; x=defaultdict(float)
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt=row["row_type"].strip(); day=row["day"].strip(); k=row["kiosk_id"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if rt not in ROWS or day not in data["days"] or k not in data["kiosks"]: errors.append(f"Line {line}: invalid key"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            x[rt,k,day]+=v
    obj=0.0
    for day in data["days"]:
        total_del=sum(x["deliver_charged",k,day] for k in data["kiosks"]); total_pick=sum(x["pickup_depleted",k,day] for k in data["kiosks"])
        if total_del > float(data["config"]["depot_daily_delivery_pool"]) + tol: errors.append(f"{day} exceeds depot delivery pool")
        if total_pick > float(data["config"]["depot_daily_pickup_pool"]) + tol: errors.append(f"{day} exceeds depot pickup pool")
    for k,row in data["kiosks"].items():
        prev_c=float(row["initial_charged"]); prev_d=float(row["initial_depleted"])
        for day in data["days"]:
            dem=data["demand"][(k,day)]; lim=data["limits"][(k,day)]; lane=data["lanes"][k]
            demand=float(dem["forecast_swaps"]); unmet=x["unmet",k,day]; served=demand-unmet
            if unmet < -tol or served < -tol: errors.append(f"{k},{day} has invalid service")
            if unmet > (1.0-float(dem["minimum_service_rate"]))*demand + tol: errors.append(f"{k},{day} misses service floor")
            deliver=x["deliver_charged",k,day]; pickup=x["pickup_depleted",k,day]; charge=x["charge_onsite",k,day]; ci=x["charged_inventory",k,day]; di=x["depleted_inventory",k,day]
            if deliver > float(lim["delivery_limit"]) + tol: errors.append(f"{k},{day} exceeds delivery limit")
            if pickup > float(lim["pickup_limit"]) + tol: errors.append(f"{k},{day} exceeds pickup limit")
            if charge > float(row["charger_slots"]) + tol: errors.append(f"{k},{day} exceeds charger slots")
            energy=charge*float(row["energy_kwh_per_charge"])
            if energy > float(lim["energy_limit_kwh"]) + tol: errors.append(f"{k},{day} exceeds site energy limit")
            if abs(ci - (prev_c + deliver + charge - served)) > 1e-4: errors.append(f"{k},{day} charged inventory balance fails")
            if abs(di - (prev_d + served - pickup - charge)) > 1e-4: errors.append(f"{k},{day} depleted inventory balance fails")
            if ci > float(row["charged_capacity"]) + tol or di > float(row["depleted_capacity"]) + tol: errors.append(f"{k},{day} exceeds inventory capacity")
            obj += deliver*float(lane["delivery_cost_per_battery"]) + pickup*float(lane["pickup_cost_per_battery"]) + energy*float(data["dayrow"][day]["electricity_price_per_kwh"]) + (ci+0.35*di)*float(row["holding_cost_per_battery"]) + unmet*float(dem["unmet_penalty_per_swap"])
            prev_c,prev_d=ci,di
    return {"environment":ENV_NAME,"feasible":not errors,"objective":obj,"total_cost":obj,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

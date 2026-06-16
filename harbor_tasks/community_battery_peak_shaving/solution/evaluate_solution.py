#!/usr/bin/env python3
from __future__ import annotations
import argparse,csv,json,math
from collections import defaultdict
from pathlib import Path
ENV_NAME = "community_battery_peak_shaving"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS=["row_type","site_id","period","value"]; TYPES={"grid_import","charge","discharge","soc","unserved"}
def read_csv(path):
    with path.open(newline="",encoding="utf-8") as f: return list(csv.DictReader(f))
def load_data(env_dir=DEFAULT_ENV_DIR):
    d=env_dir/"data"; periods=read_csv(d/"periods.csv")
    return {"config":json.loads((d/"config.json").read_text()),"sites":{r["site_id"]:r for r in read_csv(d/"battery_sites.csv")},"periods":[r["period"] for r in periods],"period_data":{r["period"]:r for r in periods},"load":{(r["site_id"],r["period"]):r for r in read_csv(d/"site_period_load.csv")}}
def evaluate(solution_path:Path, env_dir:Path=DEFAULT_ENV_DIR):
    data=load_data(env_dir); cfg=data["config"]; tol=float(cfg["feasibility_tolerance"]); vals=defaultdict(float); errors=[]
    with solution_path.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=COLUMNS: return {"environment":ENV_NAME,"feasible":False,"errors":[f"Solution columns must be exactly {COLUMNS}"],"error_count":1}
        for line,row in enumerate(reader,start=2):
            rt,s,p=row["row_type"].strip(),row["site_id"].strip(),row["period"].strip()
            try: v=float(row["value"])
            except ValueError: errors.append(f"Line {line}: value is not numeric"); continue
            if not math.isfinite(v): errors.append(f"Line {line}: value must be finite"); continue
            if rt not in TYPES or s not in data["sites"] or p not in data["periods"]: errors.append(f"Line {line}: invalid row"); continue
            if v < -tol: errors.append(f"Line {line}: negative value"); continue
            vals[rt,s,p]+=v
    objective=0.0; peak=0.0
    for p in data["periods"]:
        peak=max(peak,sum(vals["grid_import",s,p] for s in data["sites"]))
    for s,row in data["sites"].items():
        prev=float(row["initial_soc_kwh"])
        for p in data["periods"]:
            load=data["load"][(s,p)]; gi=vals["grid_import",s,p]; ch=vals["charge",s,p]; dis=vals["discharge",s,p]; soc=vals["soc",s,p]; uns=vals["unserved",s,p]
            if gi > float(row["grid_import_limit_kw"])+tol: errors.append(f"grid import limit exceeded for {s},{p}")
            if ch > float(row["max_charge_kw"])+tol: errors.append(f"charge limit exceeded for {s},{p}")
            if dis > float(row["max_discharge_kw"])+tol: errors.append(f"discharge limit exceeded for {s},{p}")
            if uns > float(load["critical_load_kw"])+tol: errors.append(f"unserved critical load exceeded for {s},{p}")
            if abs(gi + dis + float(load["solar_kw"]) + uns - float(load["base_load_kw"]) - ch) > 1e-4*max(1.0,float(load["base_load_kw"])): errors.append(f"power balance failed for {s},{p}")
            expected=prev + float(cfg["charge_efficiency"])*ch - dis/float(cfg["discharge_efficiency"])
            if abs(soc-expected) > 1e-4*max(1.0,float(row["capacity_kwh"])): errors.append(f"SOC recursion failed for {s},{p}")
            if soc < float(row["reserve_min_kwh"])-tol or soc > float(row["capacity_kwh"])+tol: errors.append(f"SOC bounds failed for {s},{p}")
            prev=soc
            objective += gi*float(data["period_data"][p]["tariff_per_kwh"]) + (ch+dis)*float(row["cycle_cost_per_kwh"]) + uns*float(cfg["unserved_critical_penalty"])
        if prev + tol < float(row["initial_soc_kwh"])*float(cfg["final_soc_min_fraction_of_initial"]): errors.append(f"final SOC readiness failed for {s}")
    objective += peak*float(cfg["peak_charge_cost_per_kw"])
    return {"environment":ENV_NAME,"feasible":len(errors)==0,"objective":objective,"total_cost":objective,"system_peak_kw":peak,"errors":errors[:200],"error_count":len(errors)}
def main():
    p=argparse.ArgumentParser(); p.add_argument("--solution",required=True,type=Path); p.add_argument("--env-dir",default=DEFAULT_ENV_DIR,type=Path); a=p.parse_args(); print(json.dumps(evaluate(a.solution,a.env_dir),indent=2,sort_keys=True))
if __name__=="__main__": main()

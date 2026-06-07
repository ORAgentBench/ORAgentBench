#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    connected,
    f,
    flag,
    hours,
    i,
    load_data,
    renewable_available,
    validate_and_score,
)


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool):
    data = load_data(env_dir)
    config = data["config"]
    hrs = hours(data)
    scenarios = data["scenarios"]
    generators = data["generators"]
    storage = data["storage"]
    ev_clusters = data["ev_clusters"]

    model = Model("robust_microgrid_islanding_dispatch")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    commit = {(gid, h): model.addVar(vtype="B", name=f"commit_{gid}_{h}") for gid in generators for h in hrs}
    startup = {(gid, h): model.addVar(vtype="B", name=f"startup_{gid}_{h}") for gid in generators for h in hrs}
    shutdown = {(gid, h): model.addVar(vtype="B", name=f"shutdown_{gid}_{h}") for gid in generators for h in hrs}

    first_hour = min(hrs)
    for gid, gen in generators.items():
        for h in hrs:
            prior = int(config["initial_commitment"].get(gid, 0)) if h == first_hour else commit[(gid, h - 1)]
            model.addCons(startup[(gid, h)] >= commit[(gid, h)] - prior, name=f"startup_link_{gid}_{h}")
            model.addCons(shutdown[(gid, h)] >= prior - commit[(gid, h)], name=f"shutdown_link_{gid}_{h}")
            up_window = [t for t in hrs if h <= t < h + i(gen, "min_up_hours")]
            down_window = [t for t in hrs if h <= t < h + i(gen, "min_down_hours")]
            if up_window:
                model.addCons(quicksum(commit[(gid, t)] for t in up_window) >= len(up_window) * startup[(gid, h)], name=f"min_up_{gid}_{h}")
            if down_window:
                model.addCons(quicksum(1 - commit[(gid, t)] for t in down_window) >= len(down_window) * shutdown[(gid, h)], name=f"min_down_{gid}_{h}")

    gen_power = {}
    gen_reserve = {}
    grid_import = {}
    ren_used = {}
    ren_curtail = {}
    dr = {}
    shed = {}
    st_charge = {}
    st_discharge = {}
    st_soc = {}
    st_reserve = {}
    st_charge_mode = {}
    ev_charge = {}
    ev_discharge = {}
    ev_soc = {}
    ev_reserve = {}
    ev_charge_mode = {}

    for sid in scenarios:
        for h in hrs:
            grid_import[(sid, h)] = model.addVar(lb=0.0, name=f"grid_{sid}_{h}")
            dr[(sid, h)] = model.addVar(lb=0.0, name=f"dr_{sid}_{h}")
            shed[(sid, h)] = model.addVar(lb=0.0, name=f"shed_{sid}_{h}")
            for asset in ("pv", "wind"):
                ren_used[(sid, h, asset)] = model.addVar(lb=0.0, name=f"ren_used_{sid}_{h}_{asset}")
                ren_curtail[(sid, h, asset)] = model.addVar(lb=0.0, name=f"ren_curtail_{sid}_{h}_{asset}")
            for gid in generators:
                gen_power[(sid, h, gid)] = model.addVar(lb=0.0, name=f"p_{sid}_{h}_{gid}")
                gen_reserve[(sid, h, gid)] = model.addVar(lb=0.0, name=f"r_{sid}_{h}_{gid}")
            for bid in storage:
                st_charge[(sid, h, bid)] = model.addVar(lb=0.0, name=f"st_ch_{sid}_{h}_{bid}")
                st_discharge[(sid, h, bid)] = model.addVar(lb=0.0, name=f"st_dis_{sid}_{h}_{bid}")
                st_soc[(sid, h, bid)] = model.addVar(lb=0.0, name=f"st_soc_{sid}_{h}_{bid}")
                st_reserve[(sid, h, bid)] = model.addVar(lb=0.0, name=f"st_res_{sid}_{h}_{bid}")
                st_charge_mode[(sid, h, bid)] = model.addVar(vtype="B", name=f"st_mode_{sid}_{h}_{bid}")
            for eid in ev_clusters:
                ev_charge[(sid, h, eid)] = model.addVar(lb=0.0, name=f"ev_ch_{sid}_{h}_{eid}")
                ev_discharge[(sid, h, eid)] = model.addVar(lb=0.0, name=f"ev_dis_{sid}_{h}_{eid}")
                ev_soc[(sid, h, eid)] = model.addVar(lb=0.0, name=f"ev_soc_{sid}_{h}_{eid}")
                ev_reserve[(sid, h, eid)] = model.addVar(lb=0.0, name=f"ev_res_{sid}_{h}_{eid}")
                ev_charge_mode[(sid, h, eid)] = model.addVar(vtype="B", name=f"ev_mode_{sid}_{h}_{eid}")

    scenario_cost_exprs = {}
    for sid, scenario in scenarios.items():
        scenario_cost = 0.0
        emission_terms = []
        dr_daily_terms = []
        for h in hrs:
            hourly = data["scenario_hourly"][(sid, h)]
            period = data["time_periods"][h]
            load = f(period, "base_load_kw") * f(hourly, "load_multiplier")
            rebound = quicksum(
                dr[(sid, source_h)] * f(dr_row, "rebound_fraction")
                for source_h, dr_row in data["demand_response"].items()
                if i(dr_row, "rebound_hour") == h
            )
            dr_limit = f(data["demand_response"].get(h, {"max_curtail_kw": "0"}), "max_curtail_kw")
            model.addCons(dr[(sid, h)] <= dr_limit, name=f"dr_limit_{sid}_{h}")
            dr_daily_terms.append(dr[(sid, h)])
            model.addCons(shed[(sid, h)] <= f(hourly, "max_critical_shed_kw"), name=f"shed_cap_{sid}_{h}")
            model.addCons(
                shed[(sid, h)] <= f(period, "critical_load_kw") * f(hourly, "load_multiplier"),
                name=f"shed_critical_{sid}_{h}",
            )
            grid_cap = f(data["grid_limits"][h], "import_cap_kw") * f(hourly, "grid_import_multiplier")
            model.addCons(grid_import[(sid, h)] <= grid_cap, name=f"grid_cap_{sid}_{h}")

            for asset in ("pv", "wind"):
                available = renewable_available(data, sid, h, asset)
                model.addCons(
                    ren_used[(sid, h, asset)] + ren_curtail[(sid, h, asset)] == available,
                    name=f"ren_avail_{sid}_{h}_{asset}",
                )
                scenario_cost += ren_curtail[(sid, h, asset)] * float(config["renewable_curtailment_cost_per_kwh"])

            reserve_terms = []
            sync_reserve_terms = []
            gridforming_reserve_terms = []
            inertia_terms = []
            supply_terms = [grid_import[(sid, h)], ren_used[(sid, h, "pv")], ren_used[(sid, h, "wind")]]
            charge_terms = []

            for gid, gen in generators.items():
                power = gen_power[(sid, h, gid)]
                reserve = gen_reserve[(sid, h, gid)]
                model.addCons(power <= f(gen, "max_kw") * commit[(gid, h)], name=f"gen_max_{sid}_{h}_{gid}")
                model.addCons(power >= f(gen, "min_kw") * commit[(gid, h)], name=f"gen_min_{sid}_{h}_{gid}")
                model.addCons(reserve <= f(gen, "max_kw") * commit[(gid, h)] - power, name=f"gen_headroom_{sid}_{h}_{gid}")
                model.addCons(reserve <= f(gen, "ramp_up_kw"), name=f"gen_res_ramp_{sid}_{h}_{gid}")
                if h > first_hour:
                    prev = gen_power[(sid, h - 1, gid)]
                    model.addCons(power - prev <= f(gen, "ramp_up_kw") + f(gen, "max_kw") * startup[(gid, h)], name=f"ramp_up_{sid}_{h}_{gid}")
                    model.addCons(prev - power <= f(gen, "ramp_down_kw") + f(gen, "max_kw") * shutdown[(gid, h)], name=f"ramp_down_{sid}_{h}_{gid}")
                supply_terms.append(power)
                reserve_terms.append(reserve)
                sync_reserve_terms.append(reserve)
                inertia_terms.append(commit[(gid, h)] * f(gen, "inertia_score"))
                emission_terms.append(power * f(gen, "emission_kg_per_kwh"))
                scenario_cost += power * f(gen, "marginal_cost_per_kwh")
                scenario_cost += commit[(gid, h)] * f(gen, "no_load_cost_per_hour")
                scenario_cost += startup[(gid, h)] * f(gen, "startup_cost")

            for bid, unit in storage.items():
                charge = st_charge[(sid, h, bid)]
                discharge = st_discharge[(sid, h, bid)]
                soc = st_soc[(sid, h, bid)]
                reserve = st_reserve[(sid, h, bid)]
                mode = st_charge_mode[(sid, h, bid)]
                model.addCons(charge <= f(unit, "max_charge_kw") * mode, name=f"st_ch_mode_{sid}_{h}_{bid}")
                model.addCons(discharge <= f(unit, "max_discharge_kw") * (1 - mode), name=f"st_dis_mode_{sid}_{h}_{bid}")
                model.addCons(reserve <= f(unit, "max_discharge_kw") - discharge, name=f"st_reserve_{sid}_{h}_{bid}")
                prev_soc = f(unit, "initial_soc_kwh") if h == first_hour else st_soc[(sid, h - 1, bid)]
                model.addCons(
                    soc == prev_soc + charge * f(unit, "charge_efficiency") - discharge / f(unit, "discharge_efficiency"),
                    name=f"st_soc_{sid}_{h}_{bid}",
                )
                model.addCons(soc >= f(unit, "min_soc_kwh"), name=f"st_min_soc_{sid}_{h}_{bid}")
                model.addCons(soc <= f(unit, "max_soc_kwh"), name=f"st_max_soc_{sid}_{h}_{bid}")
                supply_terms.append(discharge)
                charge_terms.append(charge)
                reserve_terms.append(reserve)
                if flag(unit, "grid_forming"):
                    gridforming_reserve_terms.append(reserve)
                    inertia_terms.append((soc / 100.0) * f(unit, "inertia_score_per_100kwh"))
                scenario_cost += (charge + discharge) * 0.5 * f(unit, "cycle_cost_per_kwh")

            for eid, ev in ev_clusters.items():
                charge = ev_charge[(sid, h, eid)]
                discharge = ev_discharge[(sid, h, eid)]
                soc = ev_soc[(sid, h, eid)]
                reserve = ev_reserve[(sid, h, eid)]
                mode = ev_charge_mode[(sid, h, eid)]
                multiplier = f(hourly, "ev_availability_multiplier") if connected(ev, h) else 0.0
                model.addCons(charge <= f(ev, "max_charge_kw") * multiplier * mode, name=f"ev_ch_mode_{sid}_{h}_{eid}")
                model.addCons(discharge <= f(ev, "max_discharge_kw") * multiplier * (1 - mode), name=f"ev_dis_mode_{sid}_{h}_{eid}")
                model.addCons(reserve <= f(ev, "max_discharge_kw") * multiplier - discharge, name=f"ev_reserve_{sid}_{h}_{eid}")
                prev_soc = f(ev, "initial_soc_kwh") if h == first_hour else ev_soc[(sid, h - 1, eid)]
                model.addCons(
                    soc == prev_soc + charge * f(ev, "charge_efficiency") - discharge / f(ev, "discharge_efficiency"),
                    name=f"ev_soc_{sid}_{h}_{eid}",
                )
                model.addCons(soc >= f(ev, "min_soc_kwh"), name=f"ev_min_soc_{sid}_{h}_{eid}")
                model.addCons(soc <= f(ev, "max_soc_kwh"), name=f"ev_max_soc_{sid}_{h}_{eid}")
                if h == i(ev, "departure_hour") - 1:
                    model.addCons(soc >= f(ev, "target_soc_kwh"), name=f"ev_target_{sid}_{eid}")
                supply_terms.append(discharge)
                charge_terms.append(charge)
                reserve_terms.append(reserve)
                scenario_cost += (charge + discharge) * 0.5 * f(ev, "cycle_cost_per_kwh")

            model.addCons(
                quicksum(supply_terms) == load + rebound - dr[(sid, h)] - shed[(sid, h)] + quicksum(charge_terms),
                name=f"balance_{sid}_{h}",
            )
            model.addCons(quicksum(reserve_terms) >= f(hourly, "reserve_requirement_kw"), name=f"reserve_{sid}_{h}")
            if flag(hourly, "islanded"):
                model.addCons(
                    quicksum(sync_reserve_terms) >= float(config["island_min_synchronous_reserve_kw"]),
                    name=f"sync_reserve_{sid}_{h}",
                )
                model.addCons(
                    quicksum(gridforming_reserve_terms) >= float(config["grid_forming_storage_reserve_fraction"]) * f(hourly, "reserve_requirement_kw"),
                    name=f"gridforming_reserve_{sid}_{h}",
                )
                model.addCons(quicksum(inertia_terms) >= float(config["island_min_inertia_score"]), name=f"inertia_{sid}_{h}")

            scenario_cost += grid_import[(sid, h)] * f(period, "tariff_import_per_kwh")
            scenario_cost += dr[(sid, h)] * f(data["demand_response"].get(h, {"discomfort_cost_per_kwh": "0"}), "discomfort_cost_per_kwh")
            scenario_cost += shed[(sid, h)] * float(config["load_shed_penalty_per_kwh"])

        model.addCons(quicksum(dr_daily_terms) <= float(config["max_daily_dr_kwh"]), name=f"dr_daily_{sid}")
        model.addCons(quicksum(emission_terms) <= float(config["scenario_emissions_cap_kg"]), name=f"emissions_{sid}")
        for bid, unit in storage.items():
            model.addCons(st_soc[(sid, max(hrs), bid)] >= f(unit, "initial_soc_kwh"), name=f"st_terminal_{sid}_{bid}")
        scenario_cost_exprs[sid] = scenario_cost

    eta = model.addVar(lb=0.0, name="tail_eta")
    tail_excess = {sid: model.addVar(lb=0.0, name=f"tail_excess_{sid}") for sid in scenarios}
    for sid, expr in scenario_cost_exprs.items():
        model.addCons(tail_excess[sid] >= expr - eta, name=f"tail_link_{sid}")
    expected_cost = quicksum(f(scenarios[sid], "probability") * scenario_cost_exprs[sid] for sid in scenarios)
    tail_cost = eta + (1.0 / (1.0 - float(config["tail_risk_alpha"]))) * quicksum(
        f(scenarios[sid], "probability") * tail_excess[sid] for sid in scenarios
    )
    model.setObjective(expected_cost + float(config["tail_risk_weight"]) * tail_cost, "minimize")
    model.optimize()

    solution = {
        "commit": {(gid, h): model.getVal(commit[(gid, h)]) for gid in generators for h in hrs},
        "gen_power": {(sid, h, gid): model.getVal(gen_power[(sid, h, gid)]) for sid in scenarios for h in hrs for gid in generators},
        "gen_reserve": {(sid, h, gid): model.getVal(gen_reserve[(sid, h, gid)]) for sid in scenarios for h in hrs for gid in generators},
        "grid_import": {(sid, h): model.getVal(grid_import[(sid, h)]) for sid in scenarios for h in hrs},
        "ren_used": {(sid, h, asset): model.getVal(ren_used[(sid, h, asset)]) for sid in scenarios for h in hrs for asset in ("pv", "wind")},
        "ren_curtail": {(sid, h, asset): model.getVal(ren_curtail[(sid, h, asset)]) for sid in scenarios for h in hrs for asset in ("pv", "wind")},
        "dr": {(sid, h): model.getVal(dr[(sid, h)]) for sid in scenarios for h in hrs},
        "shed": {(sid, h): model.getVal(shed[(sid, h)]) for sid in scenarios for h in hrs},
        "st_charge": {(sid, h, bid): model.getVal(st_charge[(sid, h, bid)]) for sid in scenarios for h in hrs for bid in storage},
        "st_discharge": {(sid, h, bid): model.getVal(st_discharge[(sid, h, bid)]) for sid in scenarios for h in hrs for bid in storage},
        "st_soc": {(sid, h, bid): model.getVal(st_soc[(sid, h, bid)]) for sid in scenarios for h in hrs for bid in storage},
        "st_reserve": {(sid, h, bid): model.getVal(st_reserve[(sid, h, bid)]) for sid in scenarios for h in hrs for bid in storage},
        "ev_charge": {(sid, h, eid): model.getVal(ev_charge[(sid, h, eid)]) for sid in scenarios for h in hrs for eid in ev_clusters},
        "ev_discharge": {(sid, h, eid): model.getVal(ev_discharge[(sid, h, eid)]) for sid in scenarios for h in hrs for eid in ev_clusters},
        "ev_soc": {(sid, h, eid): model.getVal(ev_soc[(sid, h, eid)]) for sid in scenarios for h in hrs for eid in ev_clusters},
        "ev_reserve": {(sid, h, eid): model.getVal(ev_reserve[(sid, h, eid)]) for sid in scenarios for h in hrs for eid in ev_clusters},
    }
    payload = {
        "status": str(model.getStatus()),
        "objective": model.getObjVal() if model.getNSols() > 0 else None,
        "best_bound": model.getDualbound(),
        "gap": model.getGap() if model.getNSols() > 0 else None,
        "time_limit_seconds": time_limit,
    }
    return solution, payload


def clean(value: float) -> float:
    if abs(value) < 1e-7:
        return 0.0
    return float(value)


def write_solution(output: Path, env_dir: Path, solution: dict[str, dict]) -> None:
    data = load_data(env_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for sid in data["scenarios"]:
            for h in hours(data):
                for gid in data["generators"]:
                    writer.writerow({
                        "row_type": "generator",
                        "scenario_id": sid,
                        "hour": h,
                        "asset_id": gid,
                        "commit": int(round(solution["commit"][(gid, h)])),
                        "power_kw": clean(solution["gen_power"][(sid, h, gid)]),
                        "charge_kw": 0,
                        "discharge_kw": 0,
                        "soc_kwh": 0,
                        "curtail_kw": 0,
                        "shed_kw": 0,
                        "reserve_kw": clean(solution["gen_reserve"][(sid, h, gid)]),
                    })
                for bid in data["storage"]:
                    writer.writerow({
                        "row_type": "storage",
                        "scenario_id": sid,
                        "hour": h,
                        "asset_id": bid,
                        "commit": "",
                        "power_kw": 0,
                        "charge_kw": clean(solution["st_charge"][(sid, h, bid)]),
                        "discharge_kw": clean(solution["st_discharge"][(sid, h, bid)]),
                        "soc_kwh": clean(solution["st_soc"][(sid, h, bid)]),
                        "curtail_kw": 0,
                        "shed_kw": 0,
                        "reserve_kw": clean(solution["st_reserve"][(sid, h, bid)]),
                    })
                for eid in data["ev_clusters"]:
                    writer.writerow({
                        "row_type": "ev_cluster",
                        "scenario_id": sid,
                        "hour": h,
                        "asset_id": eid,
                        "commit": "",
                        "power_kw": 0,
                        "charge_kw": clean(solution["ev_charge"][(sid, h, eid)]),
                        "discharge_kw": clean(solution["ev_discharge"][(sid, h, eid)]),
                        "soc_kwh": clean(solution["ev_soc"][(sid, h, eid)]),
                        "curtail_kw": 0,
                        "shed_kw": 0,
                        "reserve_kw": clean(solution["ev_reserve"][(sid, h, eid)]),
                    })
                writer.writerow({
                    "row_type": "grid",
                    "scenario_id": sid,
                    "hour": h,
                    "asset_id": "grid",
                    "commit": "",
                    "power_kw": clean(solution["grid_import"][(sid, h)]),
                    "charge_kw": 0,
                    "discharge_kw": 0,
                    "soc_kwh": 0,
                    "curtail_kw": 0,
                    "shed_kw": 0,
                    "reserve_kw": 0,
                })
                for asset in ("pv", "wind"):
                    writer.writerow({
                        "row_type": "renewable",
                        "scenario_id": sid,
                        "hour": h,
                        "asset_id": asset,
                        "commit": "",
                        "power_kw": clean(solution["ren_used"][(sid, h, asset)]),
                        "charge_kw": 0,
                        "discharge_kw": 0,
                        "soc_kwh": 0,
                        "curtail_kw": clean(solution["ren_curtail"][(sid, h, asset)]),
                        "shed_kw": 0,
                        "reserve_kw": 0,
                    })
                writer.writerow({
                    "row_type": "demand_response",
                    "scenario_id": sid,
                    "hour": h,
                    "asset_id": "flex_load",
                    "commit": "",
                    "power_kw": 0,
                    "charge_kw": 0,
                    "discharge_kw": 0,
                    "soc_kwh": 0,
                    "curtail_kw": clean(solution["dr"][(sid, h)]),
                    "shed_kw": 0,
                    "reserve_kw": 0,
                })
                writer.writerow({
                    "row_type": "load_shed",
                    "scenario_id": sid,
                    "hour": h,
                    "asset_id": "critical_load",
                    "commit": "",
                    "power_kw": 0,
                    "charge_kw": 0,
                    "discharge_kw": 0,
                    "soc_kwh": 0,
                    "curtail_kw": 0,
                    "shed_kw": clean(solution["shed"][(sid, h)]),
                    "reserve_kw": 0,
                })


def main() -> int:
    parser = argparse.ArgumentParser(description="Solve robust microgrid islanding dispatch reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    solution, payload = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    write_solution(args.output, args.env_dir, solution)
    payload["evaluation"] = validate_and_score(args.output, args.env_dir)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

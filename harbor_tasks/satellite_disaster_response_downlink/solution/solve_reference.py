#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, EPS, f, flag, i, load_data, validate_and_score


def build_and_solve(env_dir: Path, time_limit: float, mip_gap: float, quiet: bool) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    data = load_data(env_dir)
    config = data["config"]
    satellites = data["satellites"]
    requests = data["requests"]
    scenarios = data["scenarios"]
    contacts = data["contacts"]
    obs_windows = data["obs_windows"]
    horizon = int(config["planning_horizon_slots"])

    model = Model("satellite_disaster_response_downlink")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    x = {
        key: model.addVar(vtype="B", name=f"x[{key[0]},{key[1]},{key[2]}]")
        for key in obs_windows
    }
    u = {
        (sid, sat, station, slot): model.addVar(vtype="B", name=f"u[{sid},{sat},{station},{slot}]")
        for sid in scenarios
        for (sat, station, slot), contact in contacts.items()
        if data["multipliers"].get((sid, station, slot), 1.0) > EPS
    }

    obs_by_request: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    obs_by_sat_request_before: dict[tuple[str, str, int], list[tuple[str, str, int]]] = defaultdict(list)
    obs_by_sat_slot: dict[tuple[str, int], list[tuple[str, str, int]]] = defaultdict(list)
    obs_by_sat: dict[str, list[tuple[str, str, int]]] = defaultdict(list)
    for key in obs_windows:
        sat, request_id, slot = key
        obs_by_request[request_id].append(key)
        obs_by_sat_slot[(sat, slot)].append(key)
        obs_by_sat[sat].append(key)
    for sat in satellites:
        for request_id in requests:
            for slot in range(horizon):
                obs_by_sat_request_before[(sat, request_id, slot)] = [
                    key for key in obs_by_request.get(request_id, []) if key[0] == sat and key[2] < slot
                ]

    q = {}
    for sid in scenarios:
        for (sat, station, slot), contact in contacts.items():
            if (sid, sat, station, slot) not in u:
                continue
            for request_id, req in requests.items():
                if slot > i(req, "deadline_slot"):
                    continue
                if not flag(data["quality"][(sid, request_id)], "usable"):
                    continue
                if not obs_by_sat_request_before[(sat, request_id, slot)]:
                    continue
                q[(sid, sat, slot, station, request_id)] = model.addVar(
                    lb=0.0,
                    name=f"q[{sid},{sat},{slot},{station},{request_id}]",
                )

    y = {
        (sid, request_id): model.addVar(vtype="B", name=f"y[{sid},{request_id}]")
        for sid in scenarios
        for request_id in requests
    }

    for request_id, keys in obs_by_request.items():
        model.addCons(quicksum(x[key] for key in keys) <= 1, name=f"observe_once[{request_id}]")
    for sat, keys in obs_by_sat.items():
        model.addCons(quicksum(x[key] for key in keys) <= int(config["max_observations_per_satellite"]), name=f"obs_count[{sat}]")
    for (sat, slot), keys in obs_by_sat_slot.items():
        model.addCons(quicksum(x[key] for key in keys) <= 1, name=f"obs_slot[{sat},{slot}]")

    for sat, keys in obs_by_sat.items():
        for key_a in keys:
            for key_b in keys:
                if key_a >= key_b:
                    continue
                slot_a = key_a[2]
                slot_b = key_b[2]
                if abs(slot_a - slot_b) <= 1:
                    high = "high" in {obs_windows[key_a]["slew_class"], obs_windows[key_b]["slew_class"]}
                    if high:
                        model.addCons(x[key_a] + x[key_b] <= 1, name=f"slew_recovery[{sat},{key_a[1]},{key_b[1]}]")

    for sid in scenarios:
        for (sat, station, slot), contact in contacts.items():
            contact_key = (sid, sat, station, slot)
            if contact_key not in u:
                continue
            contact_q = [
                var
                for (row_sid, row_sat, row_slot, row_station, _request_id), var in q.items()
                if row_sid == sid and row_sat == sat and row_slot == slot and row_station == station
            ]
            cap = f(contact, "base_capacity_gb") * data["multipliers"].get((sid, station, slot), 1.0)
            model.addCons(quicksum(contact_q) <= cap * u[contact_key], name=f"contact_cap[{sid},{sat},{station},{slot}]")
            model.addCons(
                u[contact_key] + quicksum(x[key] for key in obs_by_sat_slot.get((sat, slot), [])) <= 1,
                name=f"sat_action[{sid},{sat},{station},{slot}]",
            )

        for station in data["stations"]:
            for slot in range(horizon):
                active = [
                    u[(sid, sat, row_station, row_slot)]
                    for (row_sid, sat, row_station, row_slot) in u
                    if row_sid == sid and row_station == station and row_slot == slot
                ]
                if active:
                    model.addCons(quicksum(active) <= i(data["stations"][station], "antenna_count"), name=f"station_ant[{sid},{station},{slot}]")

        for region in sorted({row["disaster_region"] for row in requests.values()}):
            for slot in range(horizon):
                regional_q = [
                    var
                    for (row_sid, _sat, row_slot, _station, request_id), var in q.items()
                    if row_sid == sid and row_slot == slot and requests[request_id]["disaster_region"] == region
                ]
                if regional_q:
                    model.addCons(
                        quicksum(regional_q) <= data["ingest_capacity"][(sid, region, slot)],
                        name=f"ingest[{sid},{region},{slot}]",
                    )

        for request_id, req in requests.items():
            usable = flag(data["quality"][(sid, request_id)], "usable")
            request_q = [
                var for (row_sid, _sat, _slot, _station, row_request), var in q.items()
                if row_sid == sid and row_request == request_id
            ]
            model.addCons(y[(sid, request_id)] <= int(usable), name=f"usable[{sid},{request_id}]")
            model.addCons(
                y[(sid, request_id)] <= quicksum(x[key] for key in obs_by_request.get(request_id, [])),
                name=f"delivered_requires_obs[{sid},{request_id}]",
            )
            if request_q:
                model.addCons(quicksum(request_q) >= f(req, "data_gb") * y[(sid, request_id)], name=f"deliver_lb[{sid},{request_id}]")
                model.addCons(quicksum(request_q) <= f(req, "data_gb") * y[(sid, request_id)], name=f"deliver_ub[{sid},{request_id}]")
            else:
                model.addCons(y[(sid, request_id)] == 0, name=f"no_q[{sid},{request_id}]")

        for (row_sid, sat, slot, _station, request_id), var in q.items():
            if row_sid != sid:
                continue
            eligible_obs = obs_by_sat_request_before[(sat, request_id, slot)]
            model.addCons(
                var <= f(requests[request_id], "data_gb") * quicksum(x[key] for key in eligible_obs),
                name=f"q_link[{sid},{sat},{slot},{request_id}]",
            )

        for sat, sat_row in satellites.items():
            energy = {}
            spill = {}
            for slot in range(horizon):
                energy[(sat, slot)] = model.addVar(lb=0.0, ub=f(sat_row, "energy_capacity_kwh"), name=f"energy[{sid},{sat},{slot}]")
                spill[(sat, slot)] = model.addVar(lb=0.0, name=f"spill[{sid},{sat},{slot}]")
                obs_data = quicksum(f(requests[key[1]], "data_gb") * x[key] for key in obs_by_sat_slot.get((sat, slot), []))
                obs_energy = quicksum(f(obs_windows[key], "energy_kwh") * x[key] for key in obs_by_sat_slot.get((sat, slot), []))
                down_q = quicksum(
                    var
                    for (row_sid, row_sat, row_slot, _station, _request), var in q.items()
                    if row_sid == sid and row_sat == sat and row_slot == slot
                )
                memory_until_slot = (
                    f(sat_row, "initial_memory_gb")
                    + quicksum(
                        f(requests[key[1]], "data_gb") * x[key]
                        for key in obs_windows
                        if key[0] == sat and key[2] <= slot
                    )
                    - quicksum(
                        var
                        for (row_sid, row_sat, row_slot, _station, _request), var in q.items()
                        if row_sid == sid and row_sat == sat and row_slot <= slot
                    )
                )
                model.addCons(memory_until_slot <= f(sat_row, "memory_capacity_gb"), name=f"memory_cap[{sid},{sat},{slot}]")
                model.addCons(memory_until_slot >= 0.0, name=f"memory_nonneg[{sid},{sat},{slot}]")
                prev_energy = f(sat_row, "initial_energy_kwh") if slot == 0 else energy[(sat, slot - 1)]
                model.addCons(
                    energy[(sat, slot)]
                    == prev_energy
                    + f(sat_row, "solar_recharge_kwh_per_slot")
                    - obs_energy
                    - f(sat_row, "downlink_energy_kwh_per_gb") * down_q
                    - spill[(sat, slot)],
                    name=f"energy_balance[{sid},{sat},{slot}]",
                )
                model.addCons(energy[(sat, slot)] >= float(config["reserve_energy_kwh"]), name=f"energy_reserve[{sid},{sat},{slot}]")

            window = int(config["thermal_rolling_window_slots"])
            for start in range(horizon - window + 1):
                obs_thermal = quicksum(
                    f(obs_windows[key], "thermal_load") * x[key]
                    for key in obs_windows
                    if key[0] == sat and start <= key[2] < start + window
                )
                down_thermal = quicksum(
                    f(sat_row, "downlink_thermal_per_gb") * var
                    for (row_sid, row_sat, row_slot, _station, _request), var in q.items()
                    if row_sid == sid and row_sat == sat and start <= row_slot < start + window
                )
                model.addCons(
                    obs_thermal + down_thermal <= f(sat_row, "thermal_limit_rolling"),
                    name=f"thermal[{sid},{sat},{start}]",
                )

    scenario_profit_exprs: dict[str, Any] = {}
    for sid in scenarios:
        delivered_terms = []
        for request_id, req in requests.items():
            quality = data["quality"][(sid, request_id)]
            value = f(req, "mission_value") * f(quality, "value_multiplier")
            delivered_terms.append(value * y[(sid, request_id)])
            if flag(req, "critical") and flag(quality, "usable"):
                delivered_terms.append(-float(config["unmet_critical_penalty"]) * (1 - y[(sid, request_id)]))
        pair_bonus_terms = []
        for pair_id in sorted({row["stereo_pair_id"] for row in requests.values() if row["stereo_pair_id"]}):
            pair_requests = [rid for rid, row in requests.items() if row["stereo_pair_id"] == pair_id]
            pair_var = model.addVar(vtype="B", name=f"pair[{sid},{pair_id}]")
            for rid in pair_requests:
                model.addCons(pair_var <= y[(sid, rid)], name=f"pair_ub[{sid},{pair_id},{rid}]")
            model.addCons(pair_var >= quicksum(y[(sid, rid)] for rid in pair_requests) - len(pair_requests) + 1, name=f"pair_lb[{sid},{pair_id}]")
            pair_bonus_terms.append(float(config["stereo_pair_bonus"]) * pair_var)

        downlink_cost = quicksum(
            float(config["downlink_cost_per_gb"]) * var
            for (row_sid, *_), var in q.items()
            if row_sid == sid
        )
        scenario_profit = quicksum(delivered_terms) + quicksum(pair_bonus_terms) - downlink_cost
        scenario_profit_exprs[sid] = scenario_profit

        usable_critical = [rid for rid, req in requests.items() if flag(req, "critical") and flag(data["quality"][(sid, rid)], "usable")]
        if usable_critical:
            model.addCons(
                quicksum(y[(sid, rid)] for rid in usable_critical)
                >= float(config["minimum_critical_delivery_fraction"]) * len(usable_critical),
                name=f"critical_floor[{sid}]",
            )
        usable_requests = [rid for rid in requests if flag(data["quality"][(sid, rid)], "usable")]
        usable_value = sum(f(requests[rid], "mission_value") * f(data["quality"][(sid, rid)], "value_multiplier") for rid in usable_requests)
        model.addCons(
            quicksum(f(requests[rid], "mission_value") * f(data["quality"][(sid, rid)], "value_multiplier") * y[(sid, rid)] for rid in usable_requests)
            >= float(config["minimum_delivered_value_fraction"]) * usable_value,
            name=f"value_floor[{sid}]",
        )
        region_vars = []
        for region in sorted({row["disaster_region"] for row in requests.values()}):
            region_var = model.addVar(vtype="B", name=f"region[{sid},{region}]")
            region_vars.append(region_var)
            region_requests = [rid for rid, row in requests.items() if row["disaster_region"] == region and flag(data["quality"][(sid, rid)], "usable")]
            if not region_requests:
                model.addCons(region_var == 0, name=f"region_empty[{sid},{region}]")
            else:
                for rid in region_requests:
                    model.addCons(region_var >= y[(sid, rid)], name=f"region_lb[{sid},{region},{rid}]")
                model.addCons(region_var <= quicksum(y[(sid, rid)] for rid in region_requests), name=f"region_ub[{sid},{region}]")
        model.addCons(quicksum(region_vars) >= int(config["minimum_regions_delivered_per_scenario"]), name=f"region_floor[{sid}]")

    first_stage_cost = float(config["observation_fixed_cost"]) * quicksum(x[key] for key in x)
    expected_profit = quicksum(f(scenarios[sid], "probability") * scenario_profit_exprs[sid] for sid in scenarios) - first_stage_cost
    eta = model.addVar(lb=0.0, name="tail_eta")
    excess = {}
    loss = {}
    for sid in scenarios:
        loss[sid] = model.addVar(lb=0.0, name=f"shortfall[{sid}]")
        model.addCons(
            loss[sid] >= f(scenarios[sid], "target_profit") - scenario_profit_exprs[sid],
            name=f"shortfall_link[{sid}]",
        )
        excess[sid] = model.addVar(lb=0.0, name=f"tail_excess[{sid}]")
        model.addCons(
            excess[sid] >= loss[sid] - eta,
            name=f"tail_link[{sid}]",
        )
    tail_loss = eta + (1.0 / (1.0 - float(config["tail_risk_alpha"]))) * quicksum(
        f(scenarios[sid], "probability") * excess[sid] for sid in scenarios
    )
    model.setObjective(expected_profit - float(config["tail_risk_weight"]) * tail_loss, "maximize")

    model.optimize()
    status = str(model.getStatus())

    rows: list[dict[str, Any]] = []
    if model.getNSols() > 0:
        for (sat, request_id, slot), var in x.items():
            if model.getVal(var) > 0.5:
                rows.append(
                    {
                        "row_type": "observe",
                        "scenario_id": "",
                        "satellite_id": sat,
                        "slot": slot,
                        "request_id": request_id,
                        "ground_station": "",
                        "mode": "image",
                        "quantity": "",
                    }
                )
        for (sid, sat, slot, station, request_id), var in q.items():
            value = model.getVal(var)
            if value > 1e-5:
                rows.append(
                    {
                        "row_type": "downlink",
                        "scenario_id": sid,
                        "satellite_id": sat,
                        "slot": slot,
                        "request_id": request_id,
                        "ground_station": station,
                        "mode": "downlink",
                        "quantity": f"{value:.6f}",
                    }
                )
    summary = {
        "status": status,
        "objective": model.getObjVal() if model.getNSols() > 0 else None,
        "best_bound": model.getDualbound() if model.getNSols() > 0 else None,
        "gap": model.getGap() if model.getNSols() > 0 else None,
        "solutions": model.getNSols(),
        "variables": model.getNVars(),
        "constraints": model.getNConss(),
    }
    return summary, rows


def write_solution(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["row_type", "scenario_id", "satellite_id", "slot", "request_id", "ground_station", "mode", "quantity"]
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Reference solver for satellite disaster-response downlink task.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/satellite_disaster_response_downlink_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    summary, rows = build_and_solve(args.env_dir, args.time_limit, args.mip_gap, args.quiet)
    if not rows:
        print(json.dumps(summary, indent=2, sort_keys=True))
        return 1
    write_solution(args.output, rows)
    evaluation = validate_and_score(args.output, args.env_dir)
    payload = {**summary, "output": str(args.output), "evaluation": evaluation}
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if evaluation.get("feasible") else 1


if __name__ == "__main__":
    raise SystemExit(main())

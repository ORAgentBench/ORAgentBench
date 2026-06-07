#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))
from evaluate_solution import (
    DEFAULT_ENV_DIR,
    active_in_hour,
    connector_buffer_conflict,
    connector_covers,
    connector_in_outage,
    f,
    i,
    interval,
    load_data,
    overlaps,
    selected_cost,
    stage_crane_interference,
    stage_duration_valid,
    stage_move_rate,
    stage_reefer_load,
    tide_start_allowed,
    to_bool,
    validate_and_score,
)


def candidate_power_modes(vessel: dict[str, str], berth_id: str, start: int, end: int, data: dict[str, Any]) -> list[tuple[str, str]]:
    modes = [("diesel", "")]
    if not to_bool(vessel["ops_capable"]):
        return modes
    for connector_id, connector in data["connectors"].items():
        if not connector_covers(connector, berth_id):
            continue
        if f(vessel, "power_kw") > f(connector, "max_power_kw") + 1e-8:
            continue
        if connector_in_outage(connector, start, end):
            continue
        modes.append(("shore_power", connector_id))
    return modes


def build_candidates(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, list[int]]]:
    horizon = int(data["config"]["planning_horizon_hours"])
    candidates: list[dict[str, Any]] = []
    by_vessel: dict[str, list[int]] = {vessel_id: [] for vessel_id in data["vessels"]}
    handling_by_vessel: dict[str, list[dict[str, str]]] = {}
    for (vessel_id, _cranes), option in data["handling"].items():
        handling_by_vessel.setdefault(vessel_id, []).append(option)

    for vessel_id, vessel in data["vessels"].items():
        for berth_id, berth in data["berths"].items():
            if f(vessel, "length_m") > f(berth, "length_limit_m") + 1e-8:
                continue
            if f(vessel, "draft_m") > f(berth, "draft_limit_m") + 1e-8:
                continue
            for option in handling_by_vessel[vessel_id]:
                duration = i(option, "duration_hours")
                if not stage_duration_valid(duration, data):
                    continue
                first_start = i(vessel, "eta_hour")
                last_start = horizon - duration
                for start in range(first_start, last_start + 1):
                    if not tide_start_allowed(vessel_id, start, data):
                        continue
                    end = start + duration
                    for power_mode, connector_id in candidate_power_modes(vessel, berth_id, start, end, data):
                        candidate = {
                            "vessel_id": vessel_id,
                            "vessel": vessel,
                            "berth_id": berth_id,
                            "berth": berth,
                            "start": start,
                            "end": end,
                            "duration": duration,
                            "crane_count": i(option, "crane_count"),
                            "handling": option,
                            "power_mode": power_mode,
                            "ops_connector": connector_id,
                        }
                        idx = len(candidates)
                        candidates.append(candidate)
                        by_vessel[vessel_id].append(idx)
    return candidates, by_vessel


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    horizon = int(data["config"]["planning_horizon_hours"])
    candidates, by_vessel = build_candidates(data)
    if any(not indices for indices in by_vessel.values()):
        missing = [vessel_id for vessel_id, indices in by_vessel.items() if not indices]
        raise RuntimeError(f"No feasible assignment candidates for: {', '.join(missing)}")

    model = Model("green_port_berth_planning_reference")
    if quiet:
        model.hideOutput()
    if time_limit is not None:
        model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    x = {idx: model.addVar(vtype="B", name=f"x_{idx}") for idx in range(len(candidates))}

    for vessel_id, indices in by_vessel.items():
        model.addCons(quicksum(x[idx] for idx in indices) == 1, name=f"assign_once[{vessel_id}]")

    for berth_id in data["berths"]:
        for hour in range(horizon):
            terms = [x[idx] for idx, cand in enumerate(candidates) if cand["berth_id"] == berth_id and active_in_hour(cand, hour)]
            if terms:
                model.addCons(quicksum(terms) <= 1, name=f"berth[{berth_id},{hour}]")

    for cap in data["crane_caps"]:
        pool_id = cap["pool_id"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            terms = []
            for idx, cand in enumerate(candidates):
                if not active_in_hour(cand, hour):
                    continue
                if pool_id == "GLOBAL" or cand["berth"]["crane_pool"] == pool_id:
                    terms.append(cand["crane_count"] * x[idx])
            if terms:
                model.addCons(quicksum(terms) <= i(cap, "max_cranes"), name=f"crane[{pool_id},{hour}]")

    for connector_id in data["connectors"]:
        for hour in range(horizon):
            terms = [
                x[idx]
                for idx, cand in enumerate(candidates)
                if cand["power_mode"] == "shore_power"
                and cand["ops_connector"] == connector_id
                and active_in_hour(cand, hour)
            ]
            if terms:
                model.addCons(quicksum(terms) <= 1, name=f"ops[{connector_id},{hour}]")
        connector_indices = [
            idx
            for idx, cand in enumerate(candidates)
            if cand["power_mode"] == "shore_power" and cand["ops_connector"] == connector_id
        ]
        connector = data["connectors"][connector_id]
        for pos, left_idx in enumerate(connector_indices):
            left = candidates[left_idx]
            for right_idx in connector_indices[pos + 1 :]:
                right = candidates[right_idx]
                if connector_buffer_conflict(left, right, connector):
                    model.addCons(x[left_idx] + x[right_idx] <= 1, name=f"ops_buffer[{connector_id},{left_idx},{right_idx}]")

    for rule in data["crane_reposition_buffers"]:
        min_cranes = i(rule, "min_crane_count")
        buffer = i(rule, "min_reposition_hours")
        from_indices = [
            idx
            for idx, cand in enumerate(candidates)
            if cand["berth_id"] == rule["from_berth"] and cand["crane_count"] >= min_cranes
        ]
        to_indices = [
            idx
            for idx, cand in enumerate(candidates)
            if cand["berth_id"] == rule["to_berth"] and cand["crane_count"] >= min_cranes
        ]
        for left_idx in from_indices:
            left = candidates[left_idx]
            for right_idx in to_indices:
                right = candidates[right_idx]
                if left["vessel_id"] == right["vessel_id"]:
                    continue
                if left["end"] <= right["start"] and right["start"] - left["end"] < buffer:
                    model.addCons(x[left_idx] + x[right_idx] <= 1, name=f"crane_move[{rule['rule_id']},{left_idx},{right_idx}]")

    for rule in data["adjacent_crane_interference"]:
        berths_in_rule = {rule["berth_id_a"], rule["berth_id_b"]}
        for hour in range(horizon):
            terms = [
                stage_crane_interference(cand, hour, data) * x[idx]
                for idx, cand in enumerate(candidates)
                if cand["berth_id"] in berths_in_rule and active_in_hour(cand, hour)
            ]
            if terms:
                model.addCons(
                    quicksum(terms) <= f(rule, "max_combined_interference_units"),
                    name=f"adjacent_crane[{rule['rule_id']},{hour}]",
                )

    for cap in data["yard_caps"]:
        block = cap["yard_block"]
        for hour in range(i(cap, "hour_start"), i(cap, "hour_end")):
            reefer_terms = []
            move_terms = []
            for idx, cand in enumerate(candidates):
                if cand["berth"]["yard_block"] != block or not active_in_hour(cand, hour):
                    continue
                reefer_terms.append(stage_reefer_load(cand, hour, data) * x[idx])
                move_terms.append(stage_move_rate(cand, hour, data) * x[idx])
            if reefer_terms:
                model.addCons(quicksum(reefer_terms) <= f(cap, "max_reefer_plugs"), name=f"yard_reefer[{block},{hour}]")
            if move_terms:
                model.addCons(quicksum(move_terms) <= f(cap, "max_move_rate"), name=f"yard_moves[{block},{hour}]")

    for window in data["tug_windows"]:
        start_terms = []
        departure_terms = []
        for idx, cand in enumerate(candidates):
            if i(window, "hour_start") <= cand["start"] < i(window, "hour_end"):
                start_terms.append(x[idx])
            if i(window, "hour_start") <= cand["end"] < i(window, "hour_end"):
                departure_terms.append(x[idx])
        if start_terms:
            model.addCons(quicksum(start_terms) <= i(window, "max_starts"), name=f"tug_start[{window['window_id']}]")
        if departure_terms:
            model.addCons(quicksum(departure_terms) <= i(window, "max_departures"), name=f"tug_depart[{window['window_id']}]")

    by_pair_vessel = {vessel_id: indices for vessel_id, indices in by_vessel.items()}
    for rule in data["separation"]:
        left_indices = by_pair_vessel[rule["vessel_id_a"]]
        right_indices = by_pair_vessel[rule["vessel_id_b"]]
        for left_idx in left_indices:
            left = candidates[left_idx]
            for right_idx in right_indices:
                right = candidates[right_idx]
                if not overlaps(interval(left["start"], left["duration"]), interval(right["start"], right["duration"])):
                    continue
                gap = abs(i(left["berth"], "position_index") - i(right["berth"], "position_index"))
                if gap < i(rule, "min_berth_gap"):
                    model.addCons(x[left_idx] + x[right_idx] <= 1, name=f"sep[{rule['rule_id']},{left_idx},{right_idx}]")

    service_to_indices: dict[str, list[int]] = {}
    for idx, cand in enumerate(candidates):
        service_to_indices.setdefault(cand["vessel"]["service"], []).append(idx)
    for commitment in data["service_commitments"]:
        indices = service_to_indices.get(commitment["service"], [])
        shore_terms = [x[idx] for idx in indices if candidates[idx]["power_mode"] == "shore_power"]
        delay_terms = [
            max(0, candidates[idx]["end"] - i(candidates[idx]["vessel"], "due_hour")) * x[idx]
            for idx in indices
        ]
        if shore_terms or i(commitment, "min_shore_power_vessels") > 0:
            model.addCons(
                quicksum(shore_terms) >= i(commitment, "min_shore_power_vessels"),
                name=f"service_shore[{commitment['service']}]",
            )
        if delay_terms:
            model.addCons(
                quicksum(delay_terms) <= f(commitment, "max_total_delay_hours"),
                name=f"service_delay[{commitment['service']}]",
            )

    costs = [sum(selected_cost(cand, data).values()) for cand in candidates]
    model.setObjective(quicksum(costs[idx] * x[idx] for idx in range(len(candidates))), "minimize")
    model.optimize()

    status = str(model.getStatus())
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} and model.getNSols() == 0:
        raise RuntimeError(f"SCIP did not find a feasible solution. Status: {status}")

    selected = [idx for idx in range(len(candidates)) if model.getVal(x[idx]) > 0.5]
    rows = []
    for idx in sorted(selected, key=lambda item: candidates[item]["vessel_id"]):
        cand = candidates[idx]
        rows.append(
            {
                "vessel_id": cand["vessel_id"],
                "berth_id": cand["berth_id"],
                "start_hour": str(cand["start"]),
                "crane_count": str(cand["crane_count"]),
                "power_mode": cand["power_mode"],
                "ops_connector": cand["ops_connector"],
            }
        )

    if output is None:
        output = env_dir / "submissions" / "solution.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["vessel_id", "berth_id", "start_hour", "crane_count", "power_mode", "ops_connector"],
        )
        writer.writeheader()
        writer.writerows(rows)

    validation = validate_and_score(output, env_dir)
    validation["solver_status"] = status
    validation["solver_objective"] = float(model.getObjVal()) if model.getNSols() else None
    validation["best_bound"] = float(model.getDualbound()) if model.getNSols() else None
    validation["candidate_count"] = len(candidates)
    validation["output"] = str(output)
    if not validation["feasible"]:
        raise RuntimeError(f"Reference solution failed validation: {validation['errors'][:5]}")
    return validation


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

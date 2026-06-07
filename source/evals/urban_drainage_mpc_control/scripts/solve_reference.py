#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, EPS, evaluate_solution, integer, load_data, number, outfall_id, truthy


def build_model(data: dict[str, Any], time_limit: float, mip_gap: float, quiet: bool) -> tuple[Model, dict[str, Any]]:
    config = data["config"]
    horizon = int(config["planning_horizon_slots"])
    locked_slots = int(config["locked_nonanticipative_slots"])
    scenario_ids = sorted(data["scenarios"])
    control_ids = sorted(data["controls"])
    basin_ids = sorted(data["basins"])

    model = Model("urban_drainage_mpc_control")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    v = {}
    active = {}
    start = {}
    movement = {}
    for scenario_id in scenario_ids:
        for slot in range(horizon):
            for control_id in control_ids:
                control = data["controls"][control_id]
                max_allowed = number(control, "max_volume_ml") * data["availability"][(scenario_id, control_id, slot)]
                v[(scenario_id, slot, control_id)] = model.addVar(
                    lb=0.0,
                    ub=max_allowed,
                    name=f"v[{scenario_id},{slot},{control_id}]",
                )
                active[(scenario_id, slot, control_id)] = model.addVar(
                    vtype="B",
                    name=f"active[{scenario_id},{slot},{control_id}]",
                )
                start[(scenario_id, slot, control_id)] = model.addVar(
                    vtype="B",
                    name=f"start[{scenario_id},{slot},{control_id}]",
                )
                movement[(scenario_id, slot, control_id)] = model.addVar(
                    lb=0.0,
                    name=f"move[{scenario_id},{slot},{control_id}]",
                )
                model.addCons(v[(scenario_id, slot, control_id)] <= max_allowed * active[(scenario_id, slot, control_id)])
                min_positive = number(control, "min_positive_volume_ml")
                if min_positive > EPS:
                    model.addCons(v[(scenario_id, slot, control_id)] >= min_positive * active[(scenario_id, slot, control_id)])
                if control["to_node"] in data["basins"] and slot + integer(control, "travel_delay_slots") >= horizon:
                    model.addCons(v[(scenario_id, slot, control_id)] == 0.0, name=f"arrival_horizon[{scenario_id},{slot},{control_id}]")
                prev_v = 0.0 if slot == 0 else v[(scenario_id, slot - 1, control_id)]
                prev_active = 0.0 if slot == 0 else active[(scenario_id, slot - 1, control_id)]
                model.addCons(v[(scenario_id, slot, control_id)] - prev_v <= number(control, "ramp_volume_ml"))
                model.addCons(prev_v - v[(scenario_id, slot, control_id)] <= number(control, "ramp_volume_ml"))
                model.addCons(movement[(scenario_id, slot, control_id)] >= v[(scenario_id, slot, control_id)] - prev_v)
                model.addCons(movement[(scenario_id, slot, control_id)] >= prev_v - v[(scenario_id, slot, control_id)])
                model.addCons(start[(scenario_id, slot, control_id)] >= active[(scenario_id, slot, control_id)] - prev_active)

    first_scenario = scenario_ids[0]
    for scenario_id in scenario_ids[1:]:
        for slot in range(locked_slots):
            for control_id in control_ids:
                model.addCons(
                    v[(scenario_id, slot, control_id)] == v[(first_scenario, slot, control_id)],
                    name=f"nonanticipative[{scenario_id},{slot},{control_id}]",
                )
                model.addCons(
                    active[(scenario_id, slot, control_id)] == active[(first_scenario, slot, control_id)],
                    name=f"nonanticipative_active[{scenario_id},{slot},{control_id}]",
                )

    storage = {}
    spill = {}
    for scenario_id in scenario_ids:
        for slot in range(horizon):
            for basin_id in basin_ids:
                basin = data["basins"][basin_id]
                storage[(scenario_id, slot, basin_id)] = model.addVar(
                    lb=0.0,
                    ub=number(basin, "capacity_ml"),
                    name=f"storage[{scenario_id},{slot},{basin_id}]",
                )
                spill[(scenario_id, slot, basin_id)] = model.addVar(
                    lb=0.0,
                    name=f"spill[{scenario_id},{slot},{basin_id}]",
                )

    scenario_cost_expr: dict[str, Any] = {}
    district_expected_spill = defaultdict(list)
    for scenario_id in scenario_ids:
        cost_terms = []
        for slot in range(horizon):
            treatment_terms = []
            outfall_terms: dict[str, list[Any]] = defaultdict(list)
            group_terms: dict[str, list[Any]] = defaultdict(list)
            group_start_terms: dict[str, list[Any]] = defaultdict(list)
            outgoing: dict[str, list[Any]] = defaultdict(list)

            for control_id in control_ids:
                control = data["controls"][control_id]
                var = v[(scenario_id, slot, control_id)]
                outgoing[control["from_basin"]].append(var)
                if control["to_node"] == "WWTP":
                    treatment_terms.append(var)
                elif control["to_node"] not in data["basins"]:
                    outfall = outfall_id(control["to_node"])
                    if outfall is not None:
                        outfall_terms[outfall].append(var)
                group_terms[control["group_id"]].append(active[(scenario_id, slot, control_id)])
                group_start_terms[control["group_id"]].append(start[(scenario_id, slot, control_id)])
                cost_terms.append(var * number(control, "energy_kwh_per_ml") * data["tariffs"][slot])
                cost_terms.append(movement[(scenario_id, slot, control_id)] * number(control, "movement_cost_per_ml"))
                cost_terms.append(start[(scenario_id, slot, control_id)] * number(control, "start_cost"))
                if slot < int(config["first_flush_slots"]) and truthy(control, "first_flush_sensitive") and outfall_id(control["to_node"]):
                    cost_terms.append(var * float(config["first_flush_release_penalty_per_ml"]))

            if treatment_terms:
                model.addCons(
                    quicksum(treatment_terms) <= data["treatment_capacity"][(scenario_id, slot)],
                    name=f"treatment[{scenario_id},{slot}]",
                )
            for outfall, terms in outfall_terms.items():
                model.addCons(
                    quicksum(terms) <= data["outfall_limits"][(scenario_id, outfall, slot)],
                    name=f"outfall[{scenario_id},{outfall},{slot}]",
                )
            for group_id, terms in group_terms.items():
                model.addCons(
                    quicksum(terms) <= integer(data["groups"][group_id], "max_active_controls_per_slot"),
                    name=f"group_active[{scenario_id},{group_id},{slot}]",
                )

            for basin_id in basin_ids:
                prev_storage = (
                    number(data["basins"][basin_id], "initial_storage_ml")
                    if slot == 0
                    else storage[(scenario_id, slot - 1, basin_id)]
                )
                inflow = data["inflows"][(scenario_id, basin_id, slot)]
                out_expr = quicksum(outgoing[basin_id]) if outgoing[basin_id] else 0.0
                delayed_terms = []
                for control_id in control_ids:
                    control = data["controls"][control_id]
                    if control["to_node"] != basin_id:
                        continue
                    source_slot = slot - integer(control, "travel_delay_slots")
                    if source_slot >= 0:
                        delayed_terms.append(v[(scenario_id, source_slot, control_id)])
                in_expr = quicksum(delayed_terms) if delayed_terms else 0.0
                model.addCons(out_expr <= prev_storage + inflow, name=f"available[{scenario_id},{slot},{basin_id}]")
                model.addCons(
                    storage[(scenario_id, slot, basin_id)]
                    == prev_storage + inflow - out_expr + in_expr - spill[(scenario_id, slot, basin_id)],
                    name=f"balance[{scenario_id},{slot},{basin_id}]",
                )
                basin = data["basins"][basin_id]
                critical_multiplier = (
                    number(data["districts"][basin["district"]], "critical_multiplier")
                    if truthy(basin, "critical_asset")
                    else 1.0
                )
                cost_terms.append(spill[(scenario_id, slot, basin_id)] * number(basin, "flood_damage_cost_per_ml") * critical_multiplier)
                if truthy(basin, "combined_sewer"):
                    cost_terms.append(spill[(scenario_id, slot, basin_id)] * number(basin, "pollution_cost_per_ml"))
                district_expected_spill[basin["district"]].append(
                    number(data["scenarios"][scenario_id], "probability") * spill[(scenario_id, slot, basin_id)]
                )

        for control_id in control_ids:
            control = data["controls"][control_id]
            model.addCons(
                quicksum(start[(scenario_id, slot, control_id)] for slot in range(horizon)) <= integer(control, "max_starts"),
                name=f"control_starts[{scenario_id},{control_id}]",
            )
        for group_id, group in data["groups"].items():
            model.addCons(
                quicksum(
                    start[(scenario_id, slot, control_id)]
                    for slot in range(horizon)
                    for control_id in control_ids
                    if data["controls"][control_id]["group_id"] == group_id
                )
                <= integer(group, "max_group_starts_per_scenario"),
                name=f"group_starts[{scenario_id},{group_id}]",
            )
        for row in data["group_duty_limits"]:
            group_id = row["group_id"]
            window = integer(row, "window_slots")
            max_volume = number(row, "max_volume_ml")
            group_controls = [cid for cid in control_ids if data["controls"][cid]["group_id"] == group_id]
            for end_slot in range(horizon):
                start_slot = max(0, end_slot - window + 1)
                model.addCons(
                    quicksum(
                        v[(scenario_id, slot, control_id)]
                        for slot in range(start_slot, end_slot + 1)
                        for control_id in group_controls
                    )
                    <= max_volume,
                    name=f"group_duty[{scenario_id},{group_id},{start_slot},{end_slot}]",
                )
        for basin_id in basin_ids:
            basin = data["basins"][basin_id]
            final_excess = model.addVar(lb=0.0, name=f"final_excess[{scenario_id},{basin_id}]")
            model.addCons(
                final_excess >= storage[(scenario_id, horizon - 1, basin_id)] - number(basin, "target_final_storage_ml"),
                name=f"final_target[{scenario_id},{basin_id}]",
            )
            cost_terms.append(final_excess * float(config["final_storage_penalty_per_ml"]))

        scenario_cost_expr[scenario_id] = quicksum(cost_terms)

    district_penalty_terms = []
    for district, terms in district_expected_spill.items():
        excess = model.addVar(lb=0.0, name=f"district_excess[{district}]")
        service = data["districts"][district]
        model.addCons(excess >= quicksum(terms) - number(service, "expected_overflow_target_ml"))
        district_penalty_terms.append(
            excess * float(config["district_overflow_penalty_per_ml"]) * number(service, "critical_multiplier")
        )

    eta = model.addVar(lb=0.0, name="cvar_eta")
    z = {}
    for scenario_id in scenario_ids:
        z[scenario_id] = model.addVar(lb=0.0, name=f"cvar_excess[{scenario_id}]")
        model.addCons(z[scenario_id] >= scenario_cost_expr[scenario_id] - eta)

    expected_cost = quicksum(number(data["scenarios"][sid], "probability") * scenario_cost_expr[sid] for sid in scenario_ids)
    cvar_expr = eta + (
        1.0 / float(config["cvar_tail_probability"])
    ) * quicksum(number(data["scenarios"][sid], "probability") * z[sid] for sid in scenario_ids)
    objective = expected_cost + float(config["tail_risk_weight"]) * cvar_expr + quicksum(district_penalty_terms)
    model.setObjective(objective, "minimize")

    refs = {
        "v": v,
        "scenario_cost_expr": scenario_cost_expr,
        "scenario_ids": scenario_ids,
        "control_ids": control_ids,
        "horizon": horizon,
    }
    return model, refs


def write_solution(path: Path, data: dict[str, Any], refs: dict[str, Any], model: Model | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []
    if model is not None:
        for scenario_id in refs["scenario_ids"]:
            for slot in range(refs["horizon"]):
                for control_id in refs["control_ids"]:
                    value = model.getVal(refs["v"][(scenario_id, slot, control_id)])
                    if value > 1e-5:
                        rows.append(
                            {
                                "scenario_id": scenario_id,
                                "slot": slot,
                                "control_id": control_id,
                                "volume_ml": f"{max(0.0, value):.6f}",
                            }
                        )
    with path.open("w", newline="", encoding="utf-8") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["scenario_id", "slot", "control_id", "volume_ml"])
        writer.writeheader()
        writer.writerows(rows)


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict[str, Any]:
    data = load_data(env_dir)
    model, refs = build_model(data, time_limit, mip_gap, quiet)
    model.optimize()
    status = str(model.getStatus())
    has_solution = model.getNSols() > 0
    if has_solution:
        write_solution(output, data, refs, model)
    else:
        write_solution(output, data, refs, None)

    evaluation = evaluate_solution(output, env_dir)
    best_bound = None
    objective = evaluation.get("objective")
    if has_solution:
        try:
            best_bound = float(model.getDualbound())
            if not math.isfinite(best_bound):
                best_bound = None
        except Exception:
            best_bound = None
    return {
        "feasible": bool(evaluation.get("feasible")),
        "status": status,
        "method": "deterministic_equivalent_mip_with_cvar_and_nonanticipative_prefix",
        "objective": objective,
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "error_count": evaluation.get("error_count"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/urban_drainage_mpc_control_solution.csv"), type=Path)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    summary = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

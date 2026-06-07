#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    REQUIRED_COLUMNS,
    STAGE_WAVE,
    assignment_value,
    is_locked,
    load_data,
    num,
    parse_solution,
    previous_decisions,
    slot_index,
    validate_and_score,
)


def feasible_slots(order: dict, data: dict) -> list[str]:
    slots = []
    for slot_id, slot in data["slots_by_id"].items():
        if int(slot["last_reveal_wave"]) < int(order["reveal_wave"]):
            continue
        if slot_index(slot_id) < slot_index(order["requested_slot"]):
            continue
        if slot_index(slot_id) > slot_index(order["latest_slot"]):
            continue
        slots.append(slot_id)
    return sorted(slots, key=slot_index)


def build_and_solve(env_dir: Path, stage: str, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    data = load_data(env_dir)
    current_wave = STAGE_WAVE[stage]
    orders = {oid: row for oid, row in data["orders_by_id"].items() if int(row["reveal_wave"]) <= current_wave}
    previous, prev_errors = previous_decisions(env_dir, stage)
    if prev_errors:
        raise RuntimeError("; ".join(prev_errors))

    model = Model(f"{stage}_online_grocery_order_slot_replanning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))

    x = {}
    for oid, order in orders.items():
        for fc in sorted(data["eligible_fcs_by_order"].get(oid, [])):
            for slot in feasible_slots(order, data):
                if (fc, order["zone_id"], slot) not in data["travel_by_key"]:
                    continue
                x[(oid, fc, slot)] = model.addVar(vtype="B", name=f"x_{oid}_{fc}_{slot}")
    dispatch = {
        (fc, slot): model.addVar(vtype="B", name=f"dispatch_{fc}_{slot}")
        for fc in data["fcs_by_id"]
        for slot in data["slots_by_id"]
    }
    zone_active = {
        (fc, slot, zone): model.addVar(vtype="B", name=f"zone_active_{fc}_{slot}_{zone}")
        for fc in data["fcs_by_id"]
        for slot in data["slots_by_id"]
        for zone in data["zones_by_id"]
    }

    def accept_expr(oid: str):
        return quicksum(var for (o, _, _), var in x.items() if o == oid)

    objective_terms = []
    for oid, order in orders.items():
        expr = accept_expr(oid)
        model.addCons(expr <= 1)
        if order["service_tier"] == "premium":
            model.addCons(expr == 1)
        if oid in previous:
            prev = previous[oid]
            if prev["decision"] == "reject":
                model.addCons(expr == 0)
            else:
                model.addCons(expr == 1)
                locked = is_locked(prev["slot"], current_wave, data, order)
                if locked:
                    key = (oid, prev["fc"], prev["slot"])
                    if key not in x:
                        raise RuntimeError(f"Prior locked assignment for {oid} is no longer feasible in public data")
                    model.addCons(x[key] == 1)
                else:
                    moved_expr = quicksum(var for (o, fc, slot), var in x.items() if o == oid and (fc != prev["fc"] or slot != prev["slot"]))
                    objective_terms.append(-num(order, "change_penalty") * moved_expr)
        objective_terms.append(-num(order, "reject_penalty") * (1 - expr))
        for (o, fc, slot), var in x.items():
            if o != oid:
                continue
            value, _ = assignment_value(data, order, fc, slot)
            objective_terms.append(value * var)
            objective_terms.append(-num(data["fcs_by_id"][fc], "fixed_dispatch_cost") * 0)  # fixed cost is charged by dispatch var below
            model.addCons(var <= dispatch[(fc, slot)])
            model.addCons(var <= zone_active[(fc, slot, order["zone_id"])])

    for (fc, slot), var in dispatch.items():
        objective_terms.append(-num(data["fcs_by_id"][fc], "fixed_dispatch_cost") * var)

    for fc in data["fcs_by_id"]:
        for slot in data["slots_by_id"]:
            rule = data["zone_mix_by_key"][(current_wave, fc, slot)]
            active_zones = [zone_active[(fc, slot, zone)] for zone in data["zones_by_id"]]
            model.addCons(quicksum(active_zones) <= num(rule, "max_active_zones"))
            home_zone = data["fcs_by_id"][fc]["home_zone"]
            if int(num(rule, "home_zone_required_when_multizone")):
                model.addCons(
                    quicksum(zone_active[(fc, slot, zone)] for zone in data["zones_by_id"] if zone != home_zone)
                    <= (num(rule, "max_active_zones") - 1) * zone_active[(fc, slot, home_zone)]
                )
            cap = data["capacity_by_key"][(current_wave, fc, slot)]
            assigned = [(oid, order, x[(oid, fc, slot)]) for oid, order in orders.items() if (oid, fc, slot) in x]
            model.addCons(quicksum(num(order, "pick_minutes") * var for _, order, var in assigned) <= num(cap, "picker_minutes_capacity"))
            model.addCons(quicksum(num(data["travel_by_key"][(fc, order["zone_id"], slot)], "driver_minutes_per_order") * var for _, order, var in assigned) <= num(cap, "driver_minutes_capacity"))
            model.addCons(quicksum(num(order, "cold_totes") * var for _, order, var in assigned) <= num(cap, "cold_tote_capacity"))
            model.addCons(quicksum(num(order, "cube_liters") * var for _, order, var in assigned) <= num(cap, "cube_liters_capacity"))

    for zone_id, zone in data["zones_by_id"].items():
        zone_orders = [oid for oid, order in orders.items() if order["zone_id"] == zone_id]
        if not zone_orders:
            continue
        required = math.ceil(num(zone, f"min_accept_rate_wave{current_wave}") * len(zone_orders) - 1e-9)
        model.addCons(quicksum(accept_expr(oid) for oid in zone_orders) >= required)

    model.setObjective(quicksum(objective_terms), "maximize")
    model.optimize()
    status = str(model.getStatus())
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} or model.getNSols() == 0:
        raise RuntimeError(f"No feasible solution found; SCIP status={status}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for oid in sorted(orders):
            chosen = None
            for (o, fc, slot), var in x.items():
                if o == oid and model.getVal(var) > 0.5:
                    chosen = (fc, slot)
                    break
            if chosen:
                writer.writerow({"order_id": oid, "decision": "accept", "fulfillment_center": chosen[0], "delivery_slot": chosen[1]})
            else:
                writer.writerow({"order_id": oid, "decision": "reject", "fulfillment_center": "", "delivery_slot": ""})

    evaluation = validate_and_score(output, env_dir, stage, write_state=True)
    objective = float(evaluation["objective"])
    try:
        bound = float(model.getDualbound())
        if not math.isfinite(bound):
            bound = None
    except Exception:
        bound = None
    return {
        "stage": stage,
        "status": status,
        "objective": objective,
        "reference_objective": objective,
        "best_bound": bound,
        "objective_sense": "maximize",
        "bound_sense": "upper",
        "time_limit_seconds": time_limit,
        "mip_gap": mip_gap,
        "visible_order_count": evaluation["visible_order_count"],
        "accepted_count": evaluation["accepted_count"],
        "dispatch_count": evaluation["dispatch_count"],
        "evaluation": evaluation,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/tmp/online_grocery_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--metadata-output", type=Path)
    args = parser.parse_args()
    payload = build_and_solve(args.env_dir, args.stage, args.output, args.time_limit, args.mip_gap, args.quiet)
    if args.metadata_output:
        args.metadata_output.parent.mkdir(parents=True, exist_ok=True)
        args.metadata_output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in payload.items() if k != "evaluation"}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

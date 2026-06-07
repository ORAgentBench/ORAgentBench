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
    load_data,
    num,
    previous_decisions,
    request_value,
    stay_nights,
    validate_and_score,
)


def allowed_types(req: dict, data: dict) -> list[str]:
    ranks = data["rank_by_room_type"]
    lo = ranks[req["requested_room_type"]]
    hi = ranks[req["max_upgrade_room_type"]]
    return [rt for rt, rank in sorted(ranks.items(), key=lambda kv: kv[1]) if lo <= rank <= hi]


def build_and_solve(env_dir: Path, stage: str, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    data = load_data(env_dir)
    wave = STAGE_WAVE[stage]
    requests = {rid: row for rid, row in data["requests_by_id"].items() if int(row["reveal_wave"]) <= wave}
    previous, prev_errors = previous_decisions(env_dir, stage)
    if prev_errors:
        raise RuntimeError("; ".join(prev_errors))

    model = Model(f"{stage}_online_hotel_booking_upgrade_replanning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    ranks = data["rank_by_room_type"]

    x = {}
    for rid, req in requests.items():
        for rt in allowed_types(req, data):
            x[(rid, rt)] = model.addVar(vtype="B", name=f"x_{rid}_{rt}")

    def accept_expr(rid: str):
        return quicksum(var for (r, _), var in x.items() if r == rid)

    objective_terms = []
    for rid, req in requests.items():
        expr = accept_expr(rid)
        model.addCons(expr <= 1)
        if req["loyalty_tier"] == "platinum":
            model.addCons(expr == 1)
        if rid in previous:
            prev = previous[rid]
            if prev["decision"] == "reject":
                model.addCons(expr == 0)
            else:
                model.addCons(expr == 1)
                old_rt = prev["room_type"]
                if str(req.get("change_allowed", "0")) not in {"1", "1.0", "true", "True"}:
                    if (rid, old_rt) not in x:
                        raise RuntimeError(f"Prior assignment for {rid} is no longer feasible")
                    model.addCons(x[(rid, old_rt)] == 1)
                else:
                    # Allow same room type or an upgrade only; charge a penalty for any move.
                    for rt in allowed_types(req, data):
                        if ranks[rt] < ranks[old_rt]:
                            model.addCons(x[(rid, rt)] == 0)
                        elif rt != old_rt:
                            objective_terms.append(-num(req, "reassignment_penalty") * x[(rid, rt)])
        objective_terms.append(-num(req, "reject_penalty") * (1 - expr))
        for rt in allowed_types(req, data):
            value, _ = request_value(data, req, rt)
            objective_terms.append(value * x[(rid, rt)])

    for row in data["room_capacity"]:
        if int(row["wave"]) != wave:
            continue
        night = row["night"]
        rt = row["room_type"]
        model.addCons(quicksum(x[(rid, rt)] for rid, req in requests.items() if (rid, rt) in x and night in stay_nights(req)) <= num(row, "rooms_available"))
        model.addCons(quicksum(x[(rid, rt)] for rid, req in requests.items() if (rid, rt) in x and night in stay_nights(req) and int(float(req["accessible_required"]))) <= num(row, "accessible_rooms_available"))

    for row in data["operations_capacity"]:
        if int(row["wave"]) != wave:
            continue
        night = row["night"]
        model.addCons(quicksum(num(req, "breakfast_pax") * x[(rid, rt)] for rid, req in requests.items() for rt in allowed_types(req, data) if (rid, rt) in x and night in stay_nights(req)) <= num(row, "breakfast_pax_capacity"))
        model.addCons(quicksum(num(req, "housekeeping_minutes") * x[(rid, rt)] for rid, req in requests.items() for rt in allowed_types(req, data) if (rid, rt) in x and req["departure_night"] == night) <= num(row, "housekeeping_minutes_capacity"))

    night_set = {row["night"] for row in data["nights"]}
    for row in data["housekeeping_team_capacity"]:
        if int(row["wave"]) != wave:
            continue
        night = row["night"]
        team = row["housekeeping_team"]
        terms = []
        for rid, req in requests.items():
            for rt in allowed_types(req, data):
                if (rid, rt) not in x:
                    continue
                profile = data["room_ops_by_type"][rt]
                if profile["housekeeping_team"] != team:
                    continue
                minutes = 0.0
                if req["arrival_night"] == night and night in night_set:
                    minutes += num(profile, "arrival_setup_minutes")
                    if int(float(req["accessible_required"])):
                        minutes += num(profile, "accessible_setup_minutes")
                    if ranks[rt] > ranks[req["requested_room_type"]]:
                        minutes += num(profile, "upgrade_touch_minutes")
                if req["departure_night"] == night and night in night_set:
                    minutes += num(req, "housekeeping_minutes") + num(profile, "departure_inspection_minutes")
                if minutes:
                    terms.append(minutes * x[(rid, rt)])
        model.addCons(quicksum(terms) <= num(row, "team_minutes_capacity"))

    for channel, policy in data["policy_by_channel"].items():
        channel_requests = [rid for rid, req in requests.items() if req["channel"] == channel]
        if not channel_requests:
            continue
        required = math.ceil(num(policy, f"min_accept_rate_wave{wave}") * len(channel_requests) - 1e-9)
        model.addCons(quicksum(accept_expr(rid) for rid in channel_requests) >= required)
    if wave == 3:
        ota_requests = [rid for rid, req in requests.items() if req["channel"] == "ota"]
        max_share = num(data["policy_by_channel"]["ota"], "max_share_wave3")
        model.addCons(quicksum(accept_expr(rid) for rid in ota_requests) <= max_share * quicksum(accept_expr(rid) for rid in requests))

    model.setObjective(quicksum(objective_terms), "maximize")
    model.optimize()
    status = str(model.getStatus())
    if status not in {"optimal", "timelimit", "gaplimit", "bestsollimit"} or model.getNSols() == 0:
        raise RuntimeError(f"No feasible solution found; SCIP status={status}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        for rid in sorted(requests):
            chosen = None
            for rt in allowed_types(requests[rid], data):
                if (rid, rt) in x and model.getVal(x[(rid, rt)]) > 0.5:
                    chosen = rt
                    break
            if chosen:
                writer.writerow({"request_id": rid, "decision": "accept", "assigned_room_type": chosen})
            else:
                writer.writerow({"request_id": rid, "decision": "reject", "assigned_room_type": ""})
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
        "visible_request_count": evaluation["visible_request_count"],
        "accepted_count": evaluation["accepted_count"],
        "evaluation": evaluation,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/tmp/hotel_solution.csv"))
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

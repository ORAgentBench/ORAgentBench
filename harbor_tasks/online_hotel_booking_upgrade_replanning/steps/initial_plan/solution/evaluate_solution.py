#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_hotel_booking_upgrade_replanning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["request_id", "decision", "assigned_room_type"]
STAGE_WAVE = {"initial": 1, "wave2": 2, "wave3": 3}
PREVIOUS_FILE = {"wave2": "initial_plan.csv", "wave3": "step2_replan.csv"}
BREAKFAST_COST_PER_PAX_NIGHT = 7.8
HOUSEKEEPING_COST_PER_MINUTE = 0.32


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def night_index(night: str) -> int:
    return int(night[1:])


def stay_nights(request: dict) -> list[str]:
    return [f"N{i}" for i in range(night_index(request["arrival_night"]), night_index(request["departure_night"]))]


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    rows = {
        "requests": read_csv(data_dir / "booking_requests.csv"),
        "room_types": read_csv(data_dir / "room_types.csv"),
        "nights": read_csv(data_dir / "nights.csv"),
        "room_capacity": read_csv(data_dir / "room_capacity_by_wave.csv"),
        "operations_capacity": read_csv(data_dir / "operations_capacity_by_wave.csv"),
        "channel_policies": read_csv(data_dir / "channel_policies.csv"),
        "room_type_operations": read_csv(data_dir / "room_type_operations.csv"),
        "housekeeping_team_capacity": read_csv(data_dir / "housekeeping_team_capacity.csv"),
    }
    marker = data_dir / "current_wave.json"
    current = json.loads(marker.read_text()) if marker.exists() else {"current_wave": 1}
    return {
        **rows,
        "current": current,
        "requests_by_id": {r["request_id"]: r for r in rows["requests"]},
        "room_types_by_id": {r["room_type"]: r for r in rows["room_types"]},
        "rank_by_room_type": {r["room_type"]: int(r["rank"]) for r in rows["room_types"]},
        "capacity_by_key": {(int(r["wave"]), r["night"], r["room_type"]): r for r in rows["room_capacity"]},
        "ops_by_key": {(int(r["wave"]), r["night"]): r for r in rows["operations_capacity"]},
        "policy_by_channel": {r["channel"]: r for r in rows["channel_policies"]},
        "room_ops_by_type": {r["room_type"]: r for r in rows["room_type_operations"]},
        "team_capacity_by_key": {(int(r["wave"]), r["night"], r["housekeeping_team"]): r for r in rows["housekeeping_team_capacity"]},
    }


def parse_solution(path: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    decisions = {}
    errors = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return decisions, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            rid = row["request_id"].strip()
            decision = row["decision"].strip().lower()
            room_type = row["assigned_room_type"].strip()
            if not rid:
                errors.append(f"Line {line_no}: empty request_id")
                continue
            if rid in decisions:
                errors.append(f"Line {line_no}: duplicate request_id {rid}")
                continue
            if decision not in {"accept", "reject"}:
                errors.append(f"Line {line_no}: decision for {rid} must be accept or reject")
                continue
            if decision == "reject" and room_type:
                errors.append(f"Line {line_no}: rejected request {rid} must leave assigned_room_type blank")
            if decision == "accept" and not room_type:
                errors.append(f"Line {line_no}: accepted request {rid} must include assigned_room_type")
            decisions[rid] = {"decision": decision, "room_type": room_type}
    return decisions, errors


def previous_decisions(env_dir: Path, stage: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    if stage == "initial":
        return {}, []
    path = env_dir / "submissions" / PREVIOUS_FILE[stage]
    if not path.exists():
        return {}, [f"Missing previous plan {path}"]
    return parse_solution(path)


def request_value(data: dict, request: dict, assigned_type: str) -> tuple[float, dict[str, float]]:
    nights = stay_nights(request)
    rt = data["room_types_by_id"][assigned_type]
    requested_rank = data["rank_by_room_type"][request["requested_room_type"]]
    assigned_rank = data["rank_by_room_type"][assigned_type]
    room_cost = num(rt, "variable_cost_per_room_night") * len(nights)
    upgrade_cost = 0.0
    if assigned_rank > requested_rank:
        upgrade_cost = num(rt, "upgrade_compensation_per_night") * len(nights)
    breakfast_cost = num(request, "breakfast_pax") * len(nights) * BREAKFAST_COST_PER_PAX_NIGHT
    housekeeping_cost = num(request, "housekeeping_minutes") * HOUSEKEEPING_COST_PER_MINUTE
    value = num(request, "revenue") - room_cost - upgrade_cost - breakfast_cost - housekeeping_cost
    return value, {"room_cost": room_cost, "upgrade_cost": upgrade_cost, "breakfast_cost": breakfast_cost, "housekeeping_cost": housekeeping_cost}


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    wave = STAGE_WAVE[stage]
    visible = {rid: row for rid, row in data["requests_by_id"].items() if int(row["reveal_wave"]) <= wave}
    decisions, errors = parse_solution(solution_path)
    previous, prev_errors = previous_decisions(env_dir, stage)
    errors.extend(prev_errors)

    missing = sorted(set(visible) - set(decisions))
    extra = sorted(set(decisions) - set(visible))
    if missing:
        errors.append(f"Missing rows for visible requests: {', '.join(missing[:10])}{'...' if len(missing) > 10 else ''}")
    if extra:
        errors.append(f"Rows submitted for requests not visible in this wave: {', '.join(extra[:10])}{'...' if len(extra) > 10 else ''}")

    room_use = defaultdict(float)
    accessible_use = defaultdict(float)
    breakfast_use = defaultdict(float)
    housekeeping_use = defaultdict(float)
    housekeeping_team_use = defaultdict(float)
    visible_by_channel = defaultdict(int)
    accepted_by_channel = defaultdict(int)
    accepted_count = 0
    rejected_count = 0
    ota_accepted = 0
    accepted_state = {}
    contribution = 0.0
    reject_penalty = 0.0
    reassignment_penalty = 0.0
    components = defaultdict(float)

    for req in visible.values():
        visible_by_channel[req["channel"]] += 1

    ranks = data["rank_by_room_type"]
    for rid, dec in decisions.items():
        if rid not in visible:
            continue
        req = visible[rid]
        decision = dec["decision"]
        assigned = dec["room_type"]
        prev = previous.get(rid)
        if prev:
            if prev["decision"] == "reject" and decision == "accept":
                errors.append(f"Request {rid} was rejected earlier and cannot be accepted later")
            if prev["decision"] == "accept" and decision == "reject":
                errors.append(f"Request {rid} was accepted earlier and cannot be rejected later")
            if prev["decision"] == "accept" and decision == "accept" and assigned != prev["room_type"]:
                if str(req.get("change_allowed", "0")) not in {"1", "1.0", "true", "True"}:
                    errors.append(f"Request {rid} does not allow reassignment")
                elif assigned in ranks and prev["room_type"] in ranks and ranks[assigned] <= ranks[prev["room_type"]]:
                    errors.append(f"Request {rid} may only be moved to a higher room type")
                else:
                    reassignment_penalty += num(req, "reassignment_penalty")
        if req["loyalty_tier"] == "platinum" and decision != "accept":
            errors.append(f"Platinum request {rid} must be accepted")
        if decision == "reject":
            rejected_count += 1
            reject_penalty += num(req, "reject_penalty")
            continue
        accepted_count += 1
        accepted_by_channel[req["channel"]] += 1
        if req["channel"] == "ota":
            ota_accepted += 1
        accepted_state[rid] = {"room_type": assigned}
        if assigned not in ranks:
            errors.append(f"Request {rid}: unknown assigned room type {assigned}")
            continue
        if ranks[assigned] < ranks[req["requested_room_type"]] or ranks[assigned] > ranks[req["max_upgrade_room_type"]]:
            errors.append(f"Request {rid}: assigned room type {assigned} is outside requested/maximum upgrade range")
            continue
        val, comps = request_value(data, req, assigned)
        contribution += val
        for k, v in comps.items():
            components[k] += v
        for night in stay_nights(req):
            room_use[(night, assigned)] += 1
            if int(float(req["accessible_required"])):
                accessible_use[(night, assigned)] += 1
            breakfast_use[night] += num(req, "breakfast_pax")
        profile = data["room_ops_by_type"].get(assigned)
        if profile is None:
            errors.append(f"Request {rid}: missing room operations profile for {assigned}")
            continue
        team = profile["housekeeping_team"]
        arrival = req["arrival_night"]
        if arrival in {row["night"] for row in data["nights"]}:
            housekeeping_team_use[(arrival, team)] += num(profile, "arrival_setup_minutes")
            if int(float(req["accessible_required"])):
                housekeeping_team_use[(arrival, team)] += num(profile, "accessible_setup_minutes")
            if ranks[assigned] > ranks[req["requested_room_type"]]:
                housekeeping_team_use[(arrival, team)] += num(profile, "upgrade_touch_minutes")
        dep = req["departure_night"]
        if dep in {row["night"] for row in data["nights"]}:
            housekeeping_use[dep] += num(req, "housekeeping_minutes")
            housekeeping_team_use[(dep, team)] += num(req, "housekeeping_minutes") + num(profile, "departure_inspection_minutes")

    for (night, room_type), used in sorted(room_use.items()):
        cap = data["capacity_by_key"].get((wave, night, room_type))
        if cap is None:
            errors.append(f"Missing room capacity for wave {wave}, {night}, {room_type}")
            continue
        if used > num(cap, "rooms_available") + 1e-7:
            errors.append(f"Room capacity exceeded for {night}/{room_type}: used {used:.3f}, limit {num(cap, 'rooms_available'):.3f}")
    for (night, room_type), used in sorted(accessible_use.items()):
        cap = data["capacity_by_key"].get((wave, night, room_type))
        limit = num(cap, "accessible_rooms_available") if cap else 0.0
        if used > limit + 1e-7:
            errors.append(f"Accessible room capacity exceeded for {night}/{room_type}: used {used:.3f}, limit {limit:.3f}")
    for night, used in sorted(breakfast_use.items()):
        cap = data["ops_by_key"].get((wave, night))
        if cap and used > num(cap, "breakfast_pax_capacity") + 1e-7:
            errors.append(f"Breakfast capacity exceeded for {night}: used {used:.3f}, limit {num(cap, 'breakfast_pax_capacity'):.3f}")
    for night, used in sorted(housekeeping_use.items()):
        cap = data["ops_by_key"].get((wave, night))
        if cap and used > num(cap, "housekeeping_minutes_capacity") + 1e-7:
            errors.append(f"Housekeeping capacity exceeded for {night}: used {used:.3f}, limit {num(cap, 'housekeeping_minutes_capacity'):.3f}")
    for (night, team), used in sorted(housekeeping_team_use.items()):
        cap = data["team_capacity_by_key"].get((wave, night, team))
        if cap is None:
            errors.append(f"Missing housekeeping team capacity for wave {wave}, {night}, {team}")
        elif used > num(cap, "team_minutes_capacity") + 1e-7:
            errors.append(f"Housekeeping team capacity exceeded for {night}/{team}: used {used:.3f}, limit {num(cap, 'team_minutes_capacity'):.3f}")

    for channel, total in sorted(visible_by_channel.items()):
        policy = data["policy_by_channel"][channel]
        required = math.ceil(num(policy, f"min_accept_rate_wave{wave}") * total - 1e-9)
        if accepted_by_channel[channel] < required:
            errors.append(f"Channel {channel} acceptance below wave {wave} target: accepted {accepted_by_channel[channel]}, required {required}")
    if wave == 3 and accepted_count > 0:
        ota_limit = num(data["policy_by_channel"]["ota"], "max_share_wave3")
        if ota_accepted > math.floor(ota_limit * accepted_count + 1e-9):
            errors.append(f"OTA accepted share exceeds final-wave policy: ota {ota_accepted}, accepted {accepted_count}, limit {ota_limit:.3f}")

    objective = contribution - reject_penalty - reassignment_penalty
    feasible = not errors
    if write_state and feasible:
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"wave{wave}_hotel_state.json").write_text(json.dumps({"stage": stage, "current_wave": wave, "accepted": accepted_state, "objective": objective}, indent=2, sort_keys=True) + "\n")
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective,
        "profit": objective,
        "objective_sense": "maximize",
        "visible_request_count": len(visible),
        "accepted_count": accepted_count,
        "rejected_count": rejected_count,
        "components": {"accepted_contribution": contribution, "reject_penalty": reject_penalty, "reassignment_penalty": reassignment_penalty, **dict(components)},
        "channel_acceptance": {c: {"accepted": accepted_by_channel[c], "visible": visible_by_channel[c]} for c in sorted(visible_by_channel)},
        "room_use": {"|".join(k): v for k, v in sorted(room_use.items())},
        "breakfast_use": dict(sorted(breakfast_use.items())),
        "housekeeping_use": dict(sorted(housekeeping_use.items())),
        "housekeeping_team_use": {"|".join(k): v for k, v in sorted(housekeeping_team_use.items())},
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    payload = validate_and_score(args.solution, args.env_dir, args.stage, write_state=not args.no_write_state)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["feasible"] else 1

if __name__ == "__main__":
    raise SystemExit(main())

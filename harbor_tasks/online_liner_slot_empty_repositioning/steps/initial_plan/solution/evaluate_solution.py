#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_liner_slot_empty_repositioning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["row_type", "item_id", "decision", "leg_id", "port_id", "day", "container_type", "quantity_teu"]
STAGE_INFO = {
    "initial": {"output": "initial_plan.csv", "previous": None, "current_day": 0, "freeze_until": 0},
    "step2": {"output": "step2_replan.csv", "previous": "initial_plan.csv", "current_day": 4, "freeze_until": 5},
    "step3": {"output": "step3_replan.csv", "previous": "step2_replan.csv", "current_day": 7, "freeze_until": 8},
}
TYPES = {"STD", "REEFER"}
CARBON_PRICE_PER_KG = 0.045


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def integerish(value: float) -> bool:
    return abs(value - round(value)) <= 1e-7


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "1.0", "true", "yes"}


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    ports = read_csv(data_dir / "ports.csv")
    legs = read_csv(data_dir / "vessel_legs.csv")
    bookings = read_csv(data_dir / "bookings.csv")
    limits = read_csv(data_dir / "port_day_limits.csv")
    leases = read_csv(data_dir / "lease_options.csv")
    costs = read_csv(data_dir / "empty_reposition_costs.csv")
    rules = read_csv(data_dir / "service_rules.csv")
    protected_slots = read_csv(data_dir / "protected_slots.csv") if (data_dir / "protected_slots.csv").exists() else []
    transfer_limits = read_csv(data_dir / "transfer_limits.csv") if (data_dir / "transfer_limits.csv").exists() else []
    special_booking_rules = read_csv(data_dir / "special_booking_rules.csv") if (data_dir / "special_booking_rules.csv").exists() else []
    booking_path_rules = read_csv(data_dir / "booking_path_rules.csv") if (data_dir / "booking_path_rules.csv").exists() else []
    customs_windows = read_csv(data_dir / "customs_inspection_windows.csv") if (data_dir / "customs_inspection_windows.csv").exists() else []
    marker_path = data_dir / "current_step.json"
    marker = json.loads(marker_path.read_text(encoding="utf-8")) if marker_path.exists() else {}
    return {
        "ports": ports,
        "legs": legs,
        "bookings": bookings,
        "limits": limits,
        "leases": leases,
        "costs": costs,
        "rules": rules,
        "protected_slots": protected_slots,
        "transfer_limits": transfer_limits,
        "special_booking_rules": special_booking_rules,
        "booking_path_rules": booking_path_rules,
        "customs_windows": customs_windows,
        "marker": marker,
        "ports_by_id": {r["port_id"]: r for r in ports},
        "legs_by_id": {r["leg_id"]: r for r in legs},
        "bookings_by_id": {r["booking_id"]: r for r in bookings},
        "limits_by_key": {(r["port_id"], int(num(r, "day"))): r for r in limits},
        "lease_by_key": {(r["port_id"], int(num(r, "day")), r["container_type"]): r for r in leases},
        "move_cost_by_key": {(r["leg_id"], r["container_type"]): r for r in costs},
        "special_rules_by_booking": {r["booking_id"]: r for r in special_booking_rules},
        "path_rules_by_booking": {r["booking_id"]: r for r in booking_path_rules},
        "customs_window_by_key": {(r["port_id"], int(num(r, "day")), r["customs_group"]): r for r in customs_windows},
    }


def parse_quantity(raw: str, line_no: int, errors: list[str], label: str) -> float:
    try:
        q = float(raw)
    except (TypeError, ValueError):
        errors.append(f"Line {line_no}: quantity_teu for {label} must be numeric")
        return 0.0
    if not math.isfinite(q) or q <= 0:
        errors.append(f"Line {line_no}: quantity_teu for {label} must be positive")
        return 0.0
    if not integerish(q):
        errors.append(f"Line {line_no}: quantity_teu for {label} must be an integer TEU amount")
    return q


def parse_solution(path: Path) -> tuple[dict, list[str]]:
    errors: list[str] = []
    decisions: dict[str, str] = {}
    booking_legs: dict[str, list[str]] = defaultdict(list)
    empty_moves: list[dict] = []
    leases: list[dict] = []
    seen_move_ids: set[str] = set()
    seen_lease_ids: set[str] = set()
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {"decisions": decisions, "booking_legs": booking_legs, "empty_moves": empty_moves, "leases": leases}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            rtype = row["row_type"].strip()
            item = row["item_id"].strip()
            decision = row["decision"].strip().lower()
            leg_id = row["leg_id"].strip()
            port_id = row["port_id"].strip()
            day_raw = row["day"].strip()
            ctype = row["container_type"].strip().upper()
            qty_raw = row["quantity_teu"].strip()
            if rtype == "booking_decision":
                if not item:
                    errors.append(f"Line {line_no}: booking_decision needs item_id")
                    continue
                if item in decisions:
                    errors.append(f"Line {line_no}: duplicate booking decision for {item}")
                    continue
                if decision not in {"accept", "reject"}:
                    errors.append(f"Line {line_no}: booking decision for {item} must be accept or reject")
                if leg_id or port_id or day_raw or ctype or qty_raw:
                    errors.append(f"Line {line_no}: booking_decision row for {item} must leave non-decision fields blank")
                decisions[item] = decision
            elif rtype == "booking_leg":
                if not item or decision != "load" or not leg_id:
                    errors.append(f"Line {line_no}: booking_leg rows need item_id, decision=load, and leg_id")
                if port_id or day_raw or ctype:
                    errors.append(f"Line {line_no}: booking_leg row for {item} must leave port_id/day/container_type blank")
                if qty_raw:
                    parse_quantity(qty_raw, line_no, errors, f"booking_leg {item}")
                booking_legs[item].append(leg_id)
            elif rtype == "empty_move":
                if not item or item in seen_move_ids:
                    errors.append(f"Line {line_no}: empty_move item_id must be nonempty and unique")
                seen_move_ids.add(item)
                if decision != "move" or not leg_id or ctype not in TYPES:
                    errors.append(f"Line {line_no}: empty_move requires decision=move, leg_id, and STD/REEFER container_type")
                if port_id:
                    errors.append(f"Line {line_no}: empty_move must leave port_id blank")
                q = parse_quantity(qty_raw, line_no, errors, f"empty_move {item}") if qty_raw else 0.0
                if not qty_raw:
                    errors.append(f"Line {line_no}: empty_move {item} needs quantity_teu")
                day = None
                if day_raw:
                    try:
                        day = int(round(float(day_raw)))
                    except ValueError:
                        errors.append(f"Line {line_no}: empty_move day must be numeric when provided")
                empty_moves.append({"item_id": item, "leg_id": leg_id, "container_type": ctype, "quantity": q, "day": day})
            elif rtype == "lease":
                if not item or item in seen_lease_ids:
                    errors.append(f"Line {line_no}: lease item_id must be nonempty and unique")
                seen_lease_ids.add(item)
                if decision != "lease" or not port_id or ctype not in TYPES or not day_raw:
                    errors.append(f"Line {line_no}: lease requires decision=lease, port_id, day, and STD/REEFER container_type")
                q = parse_quantity(qty_raw, line_no, errors, f"lease {item}") if qty_raw else 0.0
                if not qty_raw:
                    errors.append(f"Line {line_no}: lease {item} needs quantity_teu")
                try:
                    day = int(round(float(day_raw)))
                except ValueError:
                    errors.append(f"Line {line_no}: lease day must be numeric")
                    day = -1
                if leg_id:
                    errors.append(f"Line {line_no}: lease must leave leg_id blank")
                leases.append({"item_id": item, "port_id": port_id, "container_type": ctype, "quantity": q, "day": day})
            elif not rtype and not any(row.values()):
                continue
            else:
                errors.append(f"Line {line_no}: unknown row_type {rtype}")
    return {"decisions": decisions, "booking_legs": dict(booking_legs), "empty_moves": empty_moves, "leases": leases}, errors


def previous_plan(env_dir: Path, stage: str) -> tuple[dict, list[str]]:
    prev = STAGE_INFO[stage]["previous"]
    if not prev:
        return {}, []
    path = env_dir / "submissions" / prev
    if not path.exists():
        return {}, [f"Missing previous plan /app/submissions/{prev}"]
    return parse_solution(path)


def path_signature(parsed: dict, booking_id: str) -> tuple[str | None, tuple[str, ...]]:
    return parsed.get("decisions", {}).get(booking_id), tuple(parsed.get("booking_legs", {}).get(booking_id, []))


def validate_booking_path(booking: dict, leg_ids: list[str], data: dict, errors: list[str]) -> tuple[float, dict] | None:
    bid = booking["booking_id"]
    if not leg_ids:
        errors.append(f"Accepted booking {bid} has no booking_leg path")
        return None
    legs = []
    for lid in leg_ids:
        leg = data["legs_by_id"].get(lid)
        if not leg:
            errors.append(f"Booking {bid} uses unknown leg {lid}")
            return None
        legs.append(leg)
    if legs[0]["from_port"] != booking["origin_port"]:
        errors.append(f"Booking {bid} path starts at {legs[0]['from_port']} instead of {booking['origin_port']}")
    if legs[-1]["to_port"] != booking["destination_port"]:
        errors.append(f"Booking {bid} path ends at {legs[-1]['to_port']} instead of {booking['destination_port']}")
    for a, b in zip(legs, legs[1:]):
        if a["to_port"] != b["from_port"]:
            errors.append(f"Booking {bid} has non-contiguous legs {a['leg_id']}->{b['leg_id']}")
        if int(num(b, "depart_day")) < int(num(a, "arrive_day")):
            errors.append(f"Booking {bid} boards {b['leg_id']} before arriving from {a['leg_id']}")
    if int(num(legs[0], "depart_day")) < int(num(booking, "earliest_load_day")):
        errors.append(f"Booking {bid} departs before earliest_load_day")
    if int(num(legs[-1], "arrive_day")) > int(num(booking, "due_arrival_day")):
        errors.append(f"Booking {bid} arrives after due_arrival_day")
    path_rule = data.get("path_rules_by_booking", {}).get(bid)
    if path_rule:
        transship_count = max(0, len(legs) - 1)
        max_transship = int(num(path_rule, "max_transship_count", 999))
        if transship_count > max_transship:
            errors.append(f"Booking {bid} exceeds max_transship_count {max_transship}")
        if truthy(path_rule.get("requires_direct")) and len(legs) != 1:
            errors.append(f"Booking {bid} requires a direct sailing under booking_path_rules")
        allowed_services = {part.strip() for part in str(path_rule.get("allowed_services", "")).split("|") if part.strip()}
        if allowed_services:
            bad_services = sorted({leg["service"] for leg in legs if leg["service"] not in allowed_services})
            if bad_services:
                errors.append(f"Booking {bid} uses disallowed service loop(s): {', '.join(bad_services)}")
    return num(booking, "teu"), {"first_leg": legs[0], "last_leg": legs[-1], "legs": legs}


def limit_for(data: dict, port_id: str, day: int, field: str) -> float:
    row = data["limits_by_key"].get((port_id, day))
    if row:
        return num(row, field)
    port = data["ports_by_id"][port_id]
    if field == "yard_capacity": return num(port, "yard_capacity")
    if field == "reefer_plug_capacity": return num(port, "reefer_plug_capacity")
    if field == "gate_out_limit": return num(port, "gate_out_default")
    if field == "gate_in_limit": return num(port, "gate_in_default")
    return 0.0




def customs_events_for_booking(data: dict, booking: dict, path: dict) -> list[tuple[str, int, str, float, bool]]:
    rule = data.get("path_rules_by_booking", {}).get(booking["booking_id"], {})
    group = rule.get("customs_group", "general") or "general"
    if group == "none":
        return []
    q = num(booking, "teu")
    legs = path["legs"]
    first = path["first_leg"]
    last = path["last_leg"]
    origin_day = int(num(first, "depart_day")) - (1 if truthy(rule.get("cold_chain_preclear")) else 0)
    events = [(booking["origin_port"], max(0, origin_day), group, q, truthy(booking.get("medical_flag")) and booking["container_type"] == "REEFER")]
    for first_leg, second_leg in zip(legs, legs[1:]):
        events.append((first_leg["to_port"], int(num(first_leg, "arrive_day")), group, q, False))
    events.append((booking["destination_port"], int(num(last, "arrive_day")), group, q, False))
    return events

def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    current = STAGE_INFO[stage]
    if data["marker"].get("freeze_until_day") is not None:
        current = {**current, "current_day": int(data["marker"].get("current_day", current["current_day"])), "freeze_until": int(data["marker"].get("freeze_until_day", current["freeze_until"]))}
    parsed, errors = parse_solution(solution_path)
    prev, prev_errors = previous_plan(env_dir, stage)
    errors.extend(prev_errors)

    bookings = data["bookings_by_id"]
    decisions = parsed["decisions"]
    missing = sorted(set(bookings) - set(decisions))
    extra = sorted(set(decisions) - set(bookings))
    if missing:
        errors.append(f"Missing booking_decision rows: {', '.join(missing[:12])}{'...' if len(missing)>12 else ''}")
    if extra:
        errors.append(f"Decision rows for bookings not currently visible: {', '.join(extra[:12])}{'...' if len(extra)>12 else ''}")
    for bid in parsed["booking_legs"]:
        if bid not in bookings:
            errors.append(f"booking_leg rows for unknown or not-visible booking {bid}")

    accepted_paths: dict[str, dict] = {}
    rejected: set[str] = set()
    change_cost = 0.0
    for bid, booking in bookings.items():
        dec = decisions.get(bid)
        if dec == "reject":
            if parsed["booking_legs"].get(bid):
                errors.append(f"Rejected booking {bid} must not have booking_leg rows")
            rejected.add(bid)
        elif dec == "accept":
            info = validate_booking_path(booking, parsed["booking_legs"].get(bid, []), data, errors)
            if info:
                qty, path = info
                accepted_paths[bid] = {**path, "quantity": qty}
        if truthy(booking.get("medical_flag")) and dec != "accept":
            errors.append(f"Medical reefer booking {bid} is mandatory once visible")
        special = data["special_rules_by_booking"].get(bid)
        if special:
            if truthy(special.get("require_accept")) and dec != "accept":
                errors.append(f"Booking {bid} is mandatory under special handling rule {special.get('rule_id', '')}")
            if dec == "accept":
                max_legs = int(num(special, "max_legs", 999))
                if len(parsed["booking_legs"].get(bid, [])) > max_legs:
                    errors.append(f"Booking {bid} exceeds special handling max_legs {max_legs}")

    if prev:
        freeze = current["freeze_until"]
        for bid in set(prev.get("decisions", {})) & set(bookings):
            prev_dec, prev_path = path_signature(prev, bid)
            dec, path = path_signature(parsed, bid)
            prev_departures = [int(num(data["legs_by_id"].get(lid, {}), "depart_day", 999)) for lid in prev_path]
            is_frozen = (prev_dec == "accept" and prev_departures and min(prev_departures) <= freeze) or (prev_dec == "reject" and int(num(bookings[bid], "earliest_load_day")) <= freeze)
            if is_frozen and (dec != prev_dec or path != prev_path):
                errors.append(f"Booking {bid} is frozen from the previous plan and cannot change decision or vessel path")
            elif not is_frozen and (dec != prev_dec or path != prev_path):
                change_cost += num(bookings[bid], "change_penalty")
            if prev_dec == "accept" and dec == "reject" and int(num(bookings[bid], "earliest_load_day")) <= current["current_day"]:
                errors.append(f"Booking {bid} had already entered execution and cannot be rejected")

    # Service floors by priority.
    for rule in data["rules"]:
        priority = rule["priority"]
        group = [b for b in bookings.values() if b["priority"] == priority]
        if not group:
            continue
        required = math.ceil(num(rule, "min_accept_rate") * len(group) - 1e-9)
        served = sum(1 for b in group if decisions.get(b["booking_id"]) == "accept")
        if served < required:
            errors.append(f"Priority group {priority} acceptance floor not met: accepted {served}, required {required}")

    leg_total = defaultdict(float); leg_reefer = defaultdict(float); leg_dg1 = defaultdict(float)
    leg_priority = defaultdict(lambda: defaultdict(float))
    transfer_reefer = defaultdict(float); transfer_dg1 = defaultdict(float)
    customs_usage = defaultdict(float); medical_customs_usage = defaultdict(float)
    gate_out = defaultdict(float); gate_in = defaultdict(float)
    add_events = defaultdict(float); sub_events = defaultdict(float)
    accepted_revenue = 0.0; rejection_penalty = 0.0
    for bid, path in accepted_paths.items():
        booking = bookings[bid]
        q = path["quantity"]
        accepted_revenue += num(booking, "revenue")
        for leg in path["legs"]:
            lid = leg["leg_id"]
            leg_total[lid] += q
            leg_priority[lid][booking["priority"]] += q
            if booking["container_type"] == "REEFER": leg_reefer[lid] += q
            if booking.get("hazmat_class") == "DG1": leg_dg1[lid] += q
        for first_leg, second_leg in zip(path["legs"], path["legs"][1:]):
            transfer_key = (first_leg["to_port"], int(num(first_leg, "arrive_day")))
            if booking["container_type"] == "REEFER":
                transfer_reefer[transfer_key] += q
            if booking.get("hazmat_class") == "DG1":
                transfer_dg1[transfer_key] += q
        for port_id, day, group, qty, medical_reefer in customs_events_for_booking(data, booking, path):
            customs_usage[(port_id, day, group)] += qty
            if medical_reefer:
                medical_customs_usage[(port_id, day, group)] += qty
        first = path["first_leg"]; last = path["last_leg"]
        origin = booking["origin_port"]; dest = booking["destination_port"]; typ = booking["container_type"]
        dep = int(num(first, "depart_day")); arr = int(num(last, "arrive_day")) + (1 if typ == "REEFER" else 0)
        sub_events[(dep, origin, typ)] += q
        gate_out[(dep, origin)] += q
        add_events[(arr, dest, typ)] += q
        gate_in[(arr, dest)] += q
    for bid in rejected:
        if bid in bookings:
            rejection_penalty += num(bookings[bid], "reject_penalty")

    move_cost = 0.0; carbon_cost = 0.0
    for mv in parsed["empty_moves"]:
        leg = data["legs_by_id"].get(mv["leg_id"])
        if not leg:
            errors.append(f"Empty move {mv['item_id']} uses unknown leg {mv['leg_id']}")
            continue
        q = mv["quantity"]; typ = mv["container_type"]; lid = mv["leg_id"]
        if mv.get("day") is not None and mv["day"] != int(num(leg, "depart_day")):
            errors.append(f"Empty move {mv['item_id']} day must match leg departure day {int(num(leg, 'depart_day'))}")
        leg_total[lid] += q
        if typ == "REEFER": leg_reefer[lid] += q
        dep = int(num(leg, "depart_day")); arr = int(num(leg, "arrive_day"))
        sub_events[(dep, leg["from_port"], typ)] += q
        add_events[(arr, leg["to_port"], typ)] += q
        gate_out[(dep, leg["from_port"])] += q
        gate_in[(arr, leg["to_port"])] += q
        cost = data["move_cost_by_key"].get((lid, typ), {})
        move_cost += q * num(cost, "cost_per_teu", 999.0)
        carbon_cost += q * num(cost, "carbon_kg_per_teu", 0.0) * CARBON_PRICE_PER_KG

    lease_cost = 0.0; lease_use = defaultdict(float)
    for lease in parsed["leases"]:
        key = (lease["port_id"], lease["day"], lease["container_type"])
        opt = data["lease_by_key"].get(key)
        if lease["port_id"] not in data["ports_by_id"]:
            errors.append(f"Lease {lease['item_id']} uses unknown port {lease['port_id']}")
            continue
        if not opt:
            errors.append(f"Lease {lease['item_id']} is not available for {key}")
            continue
        lease_use[key] += lease["quantity"]
        add_events[(lease["day"], lease["port_id"], lease["container_type"])] += lease["quantity"]
        gate_in[(lease["day"], lease["port_id"])] += lease["quantity"]
        lease_cost += lease["quantity"] * num(opt, "lease_cost_per_teu")
    for key, qty in lease_use.items():
        opt = data["lease_by_key"].get(key)
        if opt and qty > num(opt, "max_teu") + 1e-7:
            errors.append(f"Lease limit exceeded for {key}: {qty:.1f} > {num(opt, 'max_teu'):.1f}")

    for lid, leg in data["legs_by_id"].items():
        if leg_total[lid] > num(leg, "teu_capacity") + 1e-7:
            errors.append(f"Leg {lid} TEU capacity exceeded: {leg_total[lid]:.1f} > {num(leg, 'teu_capacity'):.1f}")
        if leg_reefer[lid] > num(leg, "reefer_plug_capacity") + 1e-7:
            errors.append(f"Leg {lid} reefer plug capacity exceeded: {leg_reefer[lid]:.1f} > {num(leg, 'reefer_plug_capacity'):.1f}")
        if leg_dg1[lid] > num(leg, "dg1_limit") + 1e-7:
            errors.append(f"Leg {lid} DG1 limit exceeded: {leg_dg1[lid]:.1f} > {num(leg, 'dg1_limit'):.1f}")

    for row in data["protected_slots"]:
        lid = row["leg_id"]
        priority = row["priority"]
        required = num(row, "min_teu")
        used = leg_priority[lid][priority]
        if used + 1e-7 < required:
            errors.append(f"Protected slot rule {row.get('rule_id', '')} not met on {lid}/{priority}: used {used:.1f}, required {required:.1f}")

    for row in data["transfer_limits"]:
        key = (row["port_id"], int(num(row, "day")))
        max_reefer = num(row, "max_reefer_transfer_teu", default=10**9)
        max_dg1 = num(row, "max_dg1_transfer_teu", default=10**9)
        if transfer_reefer[key] > max_reefer + 1e-7:
            errors.append(f"Reefer transfer limit exceeded at {key[0]} day {key[1]}: {transfer_reefer[key]:.1f} > {max_reefer:.1f}")
        if transfer_dg1[key] > max_dg1 + 1e-7:
            errors.append(f"DG1 transfer limit exceeded at {key[0]} day {key[1]}: {transfer_dg1[key]:.1f} > {max_dg1:.1f}")

    customs_cost = 0.0
    for (port_id, day, group), qty in customs_usage.items():
        window = data["customs_window_by_key"].get((port_id, day, group))
        if window is None:
            errors.append(f"No customs inspection window for {port_id} day {day} group {group}")
            continue
        cap = num(window, "max_teu")
        if qty > cap + 1e-7:
            errors.append(f"Customs inspection capacity exceeded at {port_id} day {day} group {group}: {qty:.1f} > {cap:.1f}")
        medical_qty = medical_customs_usage[(port_id, day, group)]
        medical_cap = num(window, "max_medical_reefer_teu", default=10**9)
        if medical_qty > medical_cap + 1e-7:
            errors.append(f"Medical reefer preclearance capacity exceeded at {port_id} day {day}: {medical_qty:.1f} > {medical_cap:.1f}")
        customs_cost += qty * num(window, "inspection_cost_per_teu")

    inv = {(p["port_id"], typ): num(p, "initial_std" if typ == "STD" else "initial_reefer") for p in data["ports"] for typ in TYPES}
    storage_cost = 0.0; inv_trace = {}
    max_day = max([14] + [int(num(l, "arrive_day")) for l in data["legs"]]) + 1
    for day in range(0, max_day + 1):
        for p in data["ports"]:
            pid = p["port_id"]
            if gate_out[(day, pid)] > limit_for(data, pid, day, "gate_out_limit") + 1e-7:
                errors.append(f"Gate-out limit exceeded at {pid} day {day}: {gate_out[(day, pid)]:.1f} > {limit_for(data, pid, day, 'gate_out_limit'):.1f}")
            if gate_in[(day, pid)] > limit_for(data, pid, day, "gate_in_limit") + 1e-7:
                errors.append(f"Gate-in limit exceeded at {pid} day {day}: {gate_in[(day, pid)]:.1f} > {limit_for(data, pid, day, 'gate_in_limit'):.1f}")
            for typ in TYPES:
                inv[(pid, typ)] += add_events[(day, pid, typ)]
                inv[(pid, typ)] -= sub_events[(day, pid, typ)]
                if inv[(pid, typ)] < -1e-7:
                    errors.append(f"Negative {typ} empty inventory at {pid} day {day}: {inv[(pid, typ)]:.1f}")
                cost_field = "storage_cost_std" if typ == "STD" else "storage_cost_reefer"
                storage_cost += max(0.0, inv[(pid, typ)]) * num(p, cost_field)
            total_inv = sum(max(0.0, inv[(pid, typ)]) for typ in TYPES)
            reefer_inv = max(0.0, inv[(pid, "REEFER")])
            if total_inv > limit_for(data, pid, day, "yard_capacity") + 1e-7:
                errors.append(f"Yard capacity exceeded at {pid} day {day}: {total_inv:.1f} > {limit_for(data, pid, day, 'yard_capacity'):.1f}")
            if reefer_inv > limit_for(data, pid, day, "reefer_plug_capacity") + 1e-7:
                errors.append(f"Reefer plug yard limit exceeded at {pid} day {day}: {reefer_inv:.1f} > {limit_for(data, pid, day, 'reefer_plug_capacity'):.1f}")
            inv_trace[f"{day}|{pid}"] = {typ: inv[(pid, typ)] for typ in sorted(TYPES)}

    objective = accepted_revenue - rejection_penalty - move_cost - lease_cost - storage_cost - carbon_cost - change_cost - customs_cost
    feasible = not errors
    if write_state and feasible:
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"{stage}_liner_state.json").write_text(json.dumps({"stage": stage, "objective": objective, "accepted": sorted(accepted_paths), "rejected": sorted(rejected)}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective,
        "profit": objective,
        "objective_sense": "maximize",
        "visible_booking_count": len(bookings),
        "accepted_count": len(accepted_paths),
        "rejected_count": len(rejected),
        "empty_move_count": len(parsed["empty_moves"]),
        "lease_count": len(parsed["leases"]),
        "components": {
            "accepted_revenue": accepted_revenue,
            "rejection_penalty": rejection_penalty,
            "empty_move_cost": move_cost,
            "lease_cost": lease_cost,
            "storage_cost": storage_cost,
            "carbon_cost": carbon_cost,
            "change_cost": change_cost,
            "customs_cost": customs_cost,
        },
        "leg_loads": {lid: {"teu": leg_total[lid], "reefer": leg_reefer[lid], "dg1": leg_dg1[lid]} for lid in sorted(data["legs_by_id"])},
        "protected_slot_loads": {lid: dict(leg_priority[lid]) for lid in sorted(leg_priority)},
        "transfer_loads": {
            "reefer": {f"{p}|{d}": v for (p, d), v in sorted(transfer_reefer.items()) if abs(v) > 1e-9},
            "dg1": {f"{p}|{d}": v for (p, d), v in sorted(transfer_dg1.items()) if abs(v) > 1e-9},
        },
        "customs_loads": {f"{p}|{d}|{g}": v for (p, d, g), v in sorted(customs_usage.items()) if abs(v) > 1e-9},
        "gate_out": {f"{d}|{p}": v for (d, p), v in sorted(gate_out.items()) if abs(v) > 1e-9},
        "gate_in": {f"{d}|{p}": v for (d, p), v in sorted(gate_in.items()) if abs(v) > 1e-9},
        "change_cost": change_cost,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_INFO), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    payload = validate_and_score(args.solution, args.env_dir, args.stage, write_state=not args.no_write_state)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["feasible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

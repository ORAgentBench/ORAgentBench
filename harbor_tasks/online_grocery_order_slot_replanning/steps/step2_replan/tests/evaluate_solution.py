#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_grocery_order_slot_replanning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["order_id", "decision", "fulfillment_center", "delivery_slot"]
STAGE_WAVE = {"initial": 1, "wave2": 2, "wave3": 3}
PREVIOUS_FILE = {"wave2": "initial_plan.csv", "wave3": "step2_replan.csv"}
OUTPUT_FILE = {"initial": "initial_plan.csv", "wave2": "step2_replan.csv", "wave3": "step3_replan.csv"}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def slot_index(slot_id: str) -> int:
    if not slot_id.startswith("S"):
        return 10**6
    return int(slot_id[1:])


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    rows = {
        "orders": read_csv(data_dir / "orders.csv"),
        "fcs": read_csv(data_dir / "fulfillment_centers.csv"),
        "slots": read_csv(data_dir / "delivery_slots.csv"),
        "zones": read_csv(data_dir / "zones.csv"),
        "capacity": read_csv(data_dir / "capacity_by_wave.csv"),
        "travel": read_csv(data_dir / "fc_zone_travel.csv"),
        "eligibility": read_csv(data_dir / "order_fulfillment_eligibility.csv"),
        "dispatch_zone_mix_rules": read_csv(data_dir / "dispatch_zone_mix_rules.csv"),
    }
    marker = data_dir / "current_wave.json"
    current = json.loads(marker.read_text()) if marker.exists() else {"current_wave": 1}
    orders = {r["order_id"]: r for r in rows["orders"]}
    return {
        **rows,
        "current": current,
        "orders_by_id": orders,
        "fcs_by_id": {r["fc_id"]: r for r in rows["fcs"]},
        "slots_by_id": {r["slot_id"]: r for r in rows["slots"]},
        "zones_by_id": {r["zone_id"]: r for r in rows["zones"]},
        "capacity_by_key": {(int(r["wave"]), r["fc_id"], r["slot_id"]): r for r in rows["capacity"]},
        "travel_by_key": {(r["fc_id"], r["zone_id"], r["slot_id"]): r for r in rows["travel"]},
        "eligibility_by_key": {(r["order_id"], r["fc_id"]): r for r in rows["eligibility"]},
        "eligible_fcs_by_order": group_eligible(rows["eligibility"]),
        "zone_mix_by_key": {(int(r["wave"]), r["fc_id"], r["slot_id"]): r for r in rows["dispatch_zone_mix_rules"]},
    }


def group_eligible(rows: list[dict[str, str]]) -> dict[str, set[str]]:
    grouped: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        grouped[row["order_id"]].add(row["fc_id"])
    return grouped


def parse_solution(path: Path) -> tuple[dict[str, dict[str, str]], list[str]]:
    decisions: dict[str, dict[str, str]] = {}
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return decisions, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            oid = row["order_id"].strip()
            if not oid:
                errors.append(f"Line {line_no}: empty order_id")
                continue
            if oid in decisions:
                errors.append(f"Line {line_no}: duplicate order_id {oid}")
                continue
            decision = row["decision"].strip().lower()
            fc = row["fulfillment_center"].strip()
            slot = row["delivery_slot"].strip()
            if decision not in {"accept", "reject"}:
                errors.append(f"Line {line_no}: decision for {oid} must be accept or reject")
                continue
            if decision == "reject" and (fc or slot):
                errors.append(f"Line {line_no}: rejected order {oid} must leave fulfillment_center and delivery_slot blank")
            if decision == "accept" and (not fc or not slot):
                errors.append(f"Line {line_no}: accepted order {oid} must include fulfillment_center and delivery_slot")
            decisions[oid] = {"decision": decision, "fc": fc, "slot": slot}
    return decisions, errors


def previous_decisions(env_dir: Path, stage: str) -> tuple[dict[str, dict[str, str]], list[str]]:
    if stage == "initial":
        return {}, []
    path = env_dir / "submissions" / PREVIOUS_FILE[stage]
    if not path.exists():
        return {}, [f"Missing previous plan {path}"]
    return parse_solution(path)


def is_locked(previous_slot: str, current_wave: int, data: dict, order: dict) -> bool:
    if str(order.get("change_allowed", "0")) not in {"1", "1.0", "true", "True"}:
        return True
    slot = data["slots_by_id"].get(previous_slot)
    if slot and int(slot["last_reveal_wave"]) < current_wave:
        return True
    return False


def assignment_value(data: dict, order: dict, fc: str, slot: str) -> tuple[float, dict[str, float]]:
    fc_row = data["fcs_by_id"][fc]
    travel = data["travel_by_key"][(fc, order["zone_id"], slot)]
    elig = data["eligibility_by_key"][(order["order_id"], fc)]
    margin = num(order, "gross_margin")
    pick_cost = num(fc_row, "pick_cost_per_min") * num(order, "pick_minutes")
    delivery_cost = num(travel, "delivery_cost_per_order")
    handling = num(elig, "handling_surcharge")
    requested = slot_index(order["requested_slot"])
    assigned = slot_index(slot)
    lateness = max(0, assigned - requested)
    late_penalty = 0.0
    if lateness:
        late_penalty = lateness * num(data["slots_by_id"][slot], "late_penalty_multiplier") * (3.6 + 0.025 * num(order, "basket_value"))
    contribution = margin - pick_cost - delivery_cost - handling - late_penalty
    return contribution, {"pick_cost": pick_cost, "delivery_cost": delivery_cost, "handling": handling, "late_penalty": late_penalty}


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    current_wave = STAGE_WAVE[stage]
    visible_orders = {oid: row for oid, row in data["orders_by_id"].items() if int(row["reveal_wave"]) <= current_wave}
    decisions, errors = parse_solution(solution_path)
    previous, previous_errors = previous_decisions(env_dir, stage)
    errors.extend(previous_errors)

    missing = sorted(set(visible_orders) - set(decisions))
    extra = sorted(set(decisions) - set(visible_orders))
    if missing:
        errors.append(f"Missing rows for visible orders: {', '.join(missing[:10])}{'...' if len(missing) > 10 else ''}")
    if extra:
        errors.append(f"Rows submitted for orders not visible in this wave: {', '.join(extra[:10])}{'...' if len(extra) > 10 else ''}")

    used_dispatch: set[tuple[str, str]] = set()
    dispatch_zones = defaultdict(set)
    capacity = defaultdict(float)
    accepted_by_zone = defaultdict(int)
    visible_by_zone = defaultdict(int)
    accepted_count = 0
    rejected_count = 0
    change_penalty = 0.0
    reject_penalty = 0.0
    contribution = 0.0
    component_totals = defaultdict(float)
    accepted_decisions: dict[str, dict[str, str]] = {}

    for order in visible_orders.values():
        visible_by_zone[order["zone_id"]] += 1

    for oid, dec in decisions.items():
        if oid not in visible_orders:
            continue
        order = visible_orders[oid]
        prev = previous.get(oid)
        decision = dec["decision"]
        fc = dec["fc"]
        slot = dec["slot"]

        if prev:
            if prev["decision"] == "reject" and decision == "accept":
                errors.append(f"Order {oid} was rejected earlier and cannot be accepted later")
            if prev["decision"] == "accept" and decision == "reject":
                errors.append(f"Order {oid} was accepted earlier and cannot be rejected later")
            if prev["decision"] == "accept" and decision == "accept":
                changed = (fc != prev["fc"] or slot != prev["slot"])
                if changed and is_locked(prev["slot"], current_wave, data, order):
                    errors.append(f"Order {oid} is locked from an earlier commitment and cannot change assignment")
                elif changed:
                    change_penalty += num(order, "change_penalty")

        if order["service_tier"] == "premium" and decision != "accept":
            errors.append(f"Premium order {oid} must be accepted")

        if decision == "reject":
            rejected_count += 1
            reject_penalty += num(order, "reject_penalty")
            continue

        accepted_count += 1
        accepted_by_zone[order["zone_id"]] += 1
        accepted_decisions[oid] = {"fc": fc, "slot": slot}
        if fc not in data["fcs_by_id"]:
            errors.append(f"Order {oid}: unknown fulfillment center {fc}")
            continue
        if slot not in data["slots_by_id"]:
            errors.append(f"Order {oid}: unknown delivery slot {slot}")
            continue
        if (oid, fc) not in data["eligibility_by_key"]:
            errors.append(f"Order {oid}: fulfillment center {fc} is not eligible")
            continue
        if int(data["slots_by_id"][slot]["last_reveal_wave"]) < int(order["reveal_wave"]):
            errors.append(f"Order {oid}: slot {slot} was already closed when the order arrived")
        if slot_index(slot) < slot_index(order["requested_slot"]) or slot_index(slot) > slot_index(order["latest_slot"]):
            errors.append(f"Order {oid}: slot {slot} is outside requested/latest window")
        if (fc, order["zone_id"], slot) not in data["travel_by_key"]:
            errors.append(f"Order {oid}: missing travel data for {fc}, {order['zone_id']}, {slot}")
            continue
        value, comps = assignment_value(data, order, fc, slot)
        contribution += value
        for k, v in comps.items():
            component_totals[k] += v
        used_dispatch.add((fc, slot))
        dispatch_zones[(fc, slot)].add(order["zone_id"])
        capacity[(fc, slot, "pick")] += num(order, "pick_minutes")
        capacity[(fc, slot, "driver")] += num(data["travel_by_key"][(fc, order["zone_id"], slot)], "driver_minutes_per_order")
        capacity[(fc, slot, "cold")] += num(order, "cold_totes")
        capacity[(fc, slot, "cube")] += num(order, "cube_liters")

    dispatch_cost = sum(num(data["fcs_by_id"][fc], "fixed_dispatch_cost") for fc, _ in used_dispatch)
    for (fc, slot), zones in sorted(dispatch_zones.items()):
        rule = data["zone_mix_by_key"].get((current_wave, fc, slot))
        if rule is None:
            errors.append(f"Missing dispatch zone mix rule for wave {current_wave}, {fc}, {slot}")
            continue
        max_zones = int(num(rule, "max_active_zones"))
        if len(zones) > max_zones:
            errors.append(f"Dispatch {fc}/{slot} serves zones {sorted(zones)}; limit is {max_zones}")
        home_zone = data["fcs_by_id"][fc]["home_zone"]
        if int(num(rule, "home_zone_required_when_multizone")) and len(zones) > 1 and home_zone not in zones:
            errors.append(f"Dispatch {fc}/{slot} mixes non-home zones {sorted(zones)} without home zone {home_zone}")
    for (fc, slot, kind), used in sorted(capacity.items()):
        cap = data["capacity_by_key"].get((current_wave, fc, slot))
        if cap is None:
            errors.append(f"Missing capacity for wave {current_wave}, {fc}, {slot}")
            continue
        field = {"pick":"picker_minutes_capacity", "driver":"driver_minutes_capacity", "cold":"cold_tote_capacity", "cube":"cube_liters_capacity"}[kind]
        limit = num(cap, field)
        if used > limit + 1e-6:
            errors.append(f"Capacity exceeded for {fc}/{slot}/{kind}: used {used:.3f}, limit {limit:.3f}")

    for zone_id, total in sorted(visible_by_zone.items()):
        rate = num(data["zones_by_id"][zone_id], f"min_accept_rate_wave{current_wave}")
        required = math.ceil(rate * total - 1e-9)
        if accepted_by_zone[zone_id] < required:
            errors.append(f"Zone {zone_id} acceptance below wave {current_wave} target: accepted {accepted_by_zone[zone_id]}, required {required}")

    objective = contribution - dispatch_cost - reject_penalty - change_penalty
    feasible = not errors
    state_payload = {
        "stage": stage,
        "current_wave": current_wave,
        "accepted": accepted_decisions,
        "visible_order_count": len(visible_orders),
        "accepted_count": accepted_count,
        "rejected_count": rejected_count,
        "objective": objective,
    }
    if write_state and feasible:
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"wave{current_wave}_accepted_state.json").write_text(json.dumps(state_payload, indent=2, sort_keys=True) + "\n")
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective,
        "profit": objective,
        "objective_sense": "maximize",
        "visible_order_count": len(visible_orders),
        "accepted_count": accepted_count,
        "rejected_count": rejected_count,
        "dispatch_count": len(used_dispatch),
        "dispatch_zones": {"|".join(k): sorted(v) for k, v in sorted(dispatch_zones.items())},
        "components": {
            "accepted_assignment_contribution": contribution,
            "dispatch_cost": dispatch_cost,
            "reject_penalty": reject_penalty,
            "change_penalty": change_penalty,
            **dict(component_totals),
        },
        "zone_acceptance": {z: {"accepted": accepted_by_zone[z], "visible": visible_by_zone[z]} for z in sorted(visible_by_zone)},
        "capacity_usage": {"|".join(k): v for k, v in sorted(capacity.items())},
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

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_electric_bus_depot_replanning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["row_type", "item_id", "bus_id", "trip_id", "charger_id", "start_min", "end_min", "energy_kwh", "decision"]
STAGE = {
    "initial": {"step": 1, "output": "initial_plan.csv", "previous": None, "current": 0, "freeze": 0},
    "step2": {"step": 2, "output": "step2_replan.csv", "previous": "initial_plan.csv", "current": 570, "freeze": 690},
    "step3": {"step": 3, "output": "step3_replan.csv", "previous": "step2_replan.csv", "current": 900, "freeze": 990},
}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def truthy(value: object) -> bool:
    return str(value).strip().lower() in {"1", "1.0", "true", "yes"}


def load_data(env_dir: Path) -> dict:
    data = env_dir / "data"
    rows = {
        "buses": read_csv(data / "buses.csv"),
        "chargers": read_csv(data / "chargers.csv"),
        "compat": read_csv(data / "bus_charger_compatibility.csv"),
        "trips": read_csv(data / "trips.csv"),
        "deadhead": read_csv(data / "deadhead_times.csv"),
        "grid": read_csv(data / "grid_periods.csv"),
        "outages": read_csv(data / "charger_outages.csv"),
        "session_limits": read_csv(data / "charger_session_limits.csv") if (data / "charger_session_limits.csv").exists() else [],
        "bus_derates": read_csv(data / "bus_event_derates.csv") if (data / "bus_event_derates.csv").exists() else [],
        "reserve": read_csv(data / "reserve_requirements.csv"),
    }
    marker = json.loads((data / "current_step.json").read_text(encoding="utf-8")) if (data / "current_step.json").exists() else {}
    return {
        **rows,
        "marker": marker,
        "buses_by_id": {r["bus_id"]: r for r in rows["buses"]},
        "chargers_by_id": {r["charger_id"]: r for r in rows["chargers"]},
        "trips_by_id": {r["trip_id"]: r for r in rows["trips"]},
        "compat_set": {(r["bus_id"], r["charger_id"]) for r in rows["compat"]},
        "deadhead_time": {(r["from_location"], r["to_location"]): num(r, "minutes") for r in rows["deadhead"]},
    }


def parse_solution(path: Path) -> tuple[dict, list[str]]:
    errors = []
    trips = {}
    charges = []
    seen_charge_ids = set()
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return {"trips": trips, "charges": charges}, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            rtype = row["row_type"].strip().lower()
            item = row["item_id"].strip()
            bus = row["bus_id"].strip()
            trip = row["trip_id"].strip()
            charger = row["charger_id"].strip()
            decision = row["decision"].strip().lower()
            def parse_int(key: str):
                raw = row[key].strip()
                if not raw:
                    return None
                try:
                    return int(round(float(raw)))
                except ValueError:
                    errors.append(f"Line {line_no}: {key} must be numeric")
                    return None
            start = parse_int("start_min")
            end = parse_int("end_min")
            try:
                energy = float(row["energy_kwh"].strip()) if row["energy_kwh"].strip() else None
            except ValueError:
                errors.append(f"Line {line_no}: energy_kwh must be numeric")
                energy = None
            if rtype == "trip":
                if not trip:
                    errors.append(f"Line {line_no}: trip row needs trip_id")
                    continue
                if trip in trips:
                    errors.append(f"Line {line_no}: duplicate trip row for {trip}")
                    continue
                if decision not in {"operate", "cancel"}:
                    errors.append(f"Line {line_no}: trip {trip} decision must be operate or cancel")
                if item or charger or start is not None or end is not None or energy is not None:
                    errors.append(f"Line {line_no}: trip row for {trip} must leave item_id, charger, time, and energy fields blank")
                if decision == "operate" and not bus:
                    errors.append(f"Line {line_no}: operated trip {trip} needs bus_id")
                if decision == "cancel" and bus:
                    errors.append(f"Line {line_no}: canceled trip {trip} must leave bus_id blank")
                trips[trip] = {"decision": decision, "bus_id": bus}
            elif rtype == "charge":
                if not item or item in seen_charge_ids:
                    errors.append(f"Line {line_no}: charge item_id must be nonempty and unique")
                seen_charge_ids.add(item)
                if decision != "charge" or not bus or not charger or start is None or end is None or energy is None:
                    errors.append(f"Line {line_no}: charge row needs decision=charge, bus_id, charger_id, start_min, end_min, and energy_kwh")
                if trip:
                    errors.append(f"Line {line_no}: charge row {item} must leave trip_id blank")
                if start is not None and end is not None and end <= start:
                    errors.append(f"Line {line_no}: charge row {item} must have end_min > start_min")
                if energy is not None and energy <= 0:
                    errors.append(f"Line {line_no}: charge row {item} needs positive energy_kwh")
                charges.append({"item_id": item, "bus_id": bus, "charger_id": charger, "start": start, "end": end, "energy": energy or 0.0})
            elif not rtype and not any(row.values()):
                continue
            else:
                errors.append(f"Line {line_no}: unknown row_type {rtype}")
    return {"trips": trips, "charges": charges}, errors


def previous_plan(env_dir: Path, stage: str) -> tuple[dict, list[str]]:
    prev = STAGE[stage]["previous"]
    if not prev:
        return {"trips": {}, "charges": []}, []
    path = env_dir / "submissions" / prev
    if not path.exists():
        return {"trips": {}, "charges": []}, [f"Missing previous plan /app/submissions/{prev}"]
    return parse_solution(path)


def overlap(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def charger_blocked(charge: dict, outages: list[dict]) -> str | None:
    for out in outages:
        if out["charger_id"] == "NONE":
            continue
        if out["charger_id"] == charge["charger_id"] and overlap(charge["start"], charge["end"], num(out, "start_min"), num(out, "end_min")) > 1e-7:
            return out.get("reason", "outage")
    return None


def relevant_derates(data: dict, bus_id: str, start: float, end: float) -> list[dict]:
    return [
        row for row in data.get("bus_derates", [])
        if row.get("bus_id") == bus_id and overlap(start, end, num(row, "start_min"), num(row, "end_min")) > 1e-7
    ]


def effective_bus_charge_kw(data: dict, bus: dict, start: float, end: float) -> float:
    limit = num(bus, "max_charge_kw")
    for row in relevant_derates(data, bus["bus_id"], start, end):
        limit = min(limit, num(row, "max_charge_kw", limit))
    return limit


def trip_energy_for_bus(data: dict, trip: dict, bus_id: str) -> float:
    energy = num(trip, "energy_kwh")
    multiplier = 1.0
    for row in relevant_derates(data, bus_id, num(trip, "depart_min"), num(trip, "arrive_min")):
        multiplier = max(multiplier, num(row, "energy_multiplier", 1.0))
    return energy * multiplier


def in_limit_scope(data: dict, charger_id: str, scope: str) -> bool:
    if scope == "all":
        return True
    charger = data["chargers_by_id"].get(charger_id)
    return bool(charger and charger.get("feeder") == scope)


def charge_signature(c: dict) -> tuple:
    return (c.get("bus_id"), c.get("charger_id"), int(c.get("start") or -1), int(c.get("end") or -1), round(float(c.get("energy") or 0.0), 2))


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    info = dict(STAGE[stage])
    if data["marker"]:
        info["current"] = int(data["marker"].get("current_min", info["current"]))
        info["freeze"] = int(data["marker"].get("freeze_until_min", info["freeze"]))
    parsed, errors = parse_solution(solution_path)
    prev, prev_errors = previous_plan(env_dir, stage)
    errors.extend(prev_errors)

    visible = data["trips_by_id"]
    missing = sorted(set(visible) - set(parsed["trips"]))
    extra = sorted(set(parsed["trips"]) - set(visible))
    if missing:
        errors.append(f"Missing trip rows: {', '.join(missing[:12])}{'...' if len(missing)>12 else ''}")
    if extra:
        errors.append(f"Trip rows not currently visible: {', '.join(extra[:12])}{'...' if len(extra)>12 else ''}")

    previous_charges = {charge_signature(c) for c in prev.get("charges", []) if (c.get("start") or 99999) <= info["freeze"]}
    current_charges = {charge_signature(c) for c in parsed["charges"] if (c.get("start") or 99999) <= info["freeze"]}
    if stage != "initial":
        for sig in sorted(previous_charges - current_charges):
            errors.append(f"Frozen or already-started charge session changed or disappeared: {sig}")
        for c in parsed["charges"]:
            if c.get("start") is not None and c["start"] < info["current"] and charge_signature(c) not in previous_charges:
                errors.append(f"New charge {c['item_id']} starts before current replanning time")

    trip_events = defaultdict(list)
    cancel_cost = 0.0
    change_cost = 0.0
    operated = 0
    for tid, trip in visible.items():
        dec = parsed["trips"].get(tid)
        if not dec:
            continue
        prev_dec = prev.get("trips", {}).get(tid)
        frozen = bool(prev_dec and num(trip, "depart_min") <= info["freeze"])
        if frozen and dec != prev_dec:
            errors.append(f"Trip {tid} departs inside the frozen window and cannot change")
        if prev_dec and prev_dec["decision"] == "operate" and dec["decision"] == "cancel":
            errors.append(f"Previously accepted trip {tid} cannot be canceled in a later step")
        if prev_dec and not frozen and dec != prev_dec:
            change_cost += 95 if dec["decision"] == "operate" else 180
        if trip["priority"] == "critical" and dec["decision"] != "operate":
            errors.append(f"Critical trip {tid} must be operated")
        if dec["decision"] == "cancel":
            cancel_cost += num(trip, "cancel_penalty")
            continue
        operated += 1
        bus = data["buses_by_id"].get(dec["bus_id"])
        if not bus:
            errors.append(f"Trip {tid}: unknown bus {dec['bus_id']}")
            continue
        if trip["bus_class_required"] == "artic" and bus["bus_class"] != "artic":
            errors.append(f"Trip {tid}: requires articulated bus")
        if truthy(trip["low_floor_required"]) and not truthy(bus["low_floor"]):
            errors.append(f"Trip {tid}: requires low-floor accessible bus")
        if truthy(trip["school_trip"]) and not truthy(bus["night_shift_ok"]):
            errors.append(f"Trip {tid}: school or protected movement cannot use restricted-shift bus")
        trip_events[dec["bus_id"]].append({"type": "trip", "id": tid, "start": int(num(trip, "depart_min")), "end": int(num(trip, "arrive_min")), "start_loc": trip["start_location"], "end_loc": trip["end_location"], "energy": trip_energy_for_bus(data, trip, dec["bus_id"]), "min_start": num(trip, "min_start_soc_kwh")})

    charge_by_charger = defaultdict(list)
    charge_energy_cost = 0.0
    carbon_cost = 0.0
    stress_cost = 0.0
    for c in parsed["charges"]:
        if c["bus_id"] not in data["buses_by_id"]:
            errors.append(f"Charge {c['item_id']}: unknown bus {c['bus_id']}")
            continue
        charger = data["chargers_by_id"].get(c["charger_id"])
        if not charger:
            errors.append(f"Charge {c['item_id']}: unknown charger {c['charger_id']}")
            continue
        if (c["bus_id"], c["charger_id"]) not in data["compat_set"]:
            errors.append(f"Charge {c['item_id']}: bus is not compatible with charger")
        if charger_blocked(c, data["outages"]):
            errors.append(f"Charge {c['item_id']} overlaps charger outage")
        duration = max(1.0, c["end"] - c["start"])
        max_energy = min(num(charger, "power_kw"), effective_bus_charge_kw(data, data["buses_by_id"][c["bus_id"]], c["start"], c["end"])) * duration / 60.0 * 0.93
        if c["energy"] > max_energy + 1e-6:
            errors.append(f"Charge {c['item_id']}: delivered energy exceeds charger/bus rate limit")
        charge_by_charger[c["charger_id"]].append(c)
        trip_events[c["bus_id"]].append({"type": "charge", "id": c["item_id"], "start": c["start"], "end": c["end"], "charger_id": c["charger_id"], "energy": c["energy"]})
        avg_kw = c["energy"] / duration * 60.0
        if avg_kw > 110:
            stress_cost += (avg_kw - 110) * duration / 60.0 * 0.055
        for gp in data["grid"]:
            ov = overlap(c["start"], c["end"], num(gp, "start_min"), num(gp, "end_min"))
            if ov > 1e-7:
                e = c["energy"] * ov / duration
                charge_energy_cost += e * num(gp, "price_per_kwh")
                carbon_cost += e * num(gp, "carbon_kg_per_kwh") * 0.027

    for charger_id, sessions in charge_by_charger.items():
        setup = num(data["chargers_by_id"].get(charger_id, {}), "setup_min")
        for a, b in zip(sorted(sessions, key=lambda x: (x["start"], x["end"])), sorted(sessions, key=lambda x: (x["start"], x["end"]))[1:]):
            if a["end"] + setup > b["start"] + 1e-7:
                errors.append(f"Charger {charger_id} has overlapping sessions {a['item_id']} and {b['item_id']} including setup buffer")

    for limit in data.get("session_limits", []):
        if limit.get("limit_id") == "BASE_NO_RESTRICTION":
            continue
        start = num(limit, "start_min")
        end = num(limit, "end_min")
        scope = limit.get("scope", "all")
        scoped = [c for c in parsed["charges"] if c.get("charger_id") in data["chargers_by_id"] and in_limit_scope(data, c["charger_id"], scope)]
        new_starts = [c for c in scoped if start <= c["start"] < end]
        if len(new_starts) > int(num(limit, "max_new_sessions")):
            errors.append(f"Charger incident limit {limit['limit_id']} allows at most {int(num(limit,'max_new_sessions'))} new starts in scope {scope}, got {len(new_starts)}")
        fast_events = sorted({start, end} | {c["start"] for c in scoped} | {c["end"] for c in scoped})
        for t in fast_events:
            if not (start <= t < end):
                continue
            active_fast = [
                c for c in scoped
                if c["start"] <= t < c["end"] and data["chargers_by_id"][c["charger_id"]]["charger_type"] == "fast"
            ]
            if len(active_fast) > int(num(limit, "max_fast_active")):
                errors.append(f"Charger incident limit {limit['limit_id']} allows at most {int(num(limit,'max_fast_active'))} active fast sessions in scope {scope} at minute {int(t)}, got {len(active_fast)}")
                break

    for gp in data["grid"]:
        feeder_kw = defaultdict(float)
        site_kw = 0.0
        for c in parsed["charges"]:
            if c["charger_id"] not in data["chargers_by_id"] or c["end"] <= c["start"]:
                continue
            ov = overlap(c["start"], c["end"], num(gp, "start_min"), num(gp, "end_min"))
            if ov <= 1e-7:
                continue
            avg_kw = c["energy"] / (c["end"] - c["start"]) * 60.0
            weighted_kw = avg_kw * ov / max(1.0, num(gp, "end_min") - num(gp, "start_min"))
            feeder = data["chargers_by_id"][c["charger_id"]]["feeder"]
            feeder_kw[feeder] += weighted_kw
            site_kw += weighted_kw
        if feeder_kw["north"] > num(gp, "north_cap_kw") + 1e-6:
            errors.append(f"North feeder cap exceeded in period {int(num(gp,'start_min'))}-{int(num(gp,'end_min'))}")
        if feeder_kw["south"] > num(gp, "south_cap_kw") + 1e-6:
            errors.append(f"South feeder cap exceeded in period {int(num(gp,'start_min'))}-{int(num(gp,'end_min'))}")
        if site_kw > num(gp, "site_cap_kw") + 1e-6:
            errors.append(f"Site cap exceeded in period {int(num(gp,'start_min'))}-{int(num(gp,'end_min'))}")

    soc_at_time = {bus["bus_id"]: [] for bus in data["buses"]}
    for bus_id, bus in data["buses_by_id"].items():
        events = sorted(trip_events[bus_id], key=lambda e: (e["start"], e["end"], e["type"]))
        soc = num(bus, "initial_soc_kwh")
        loc = "DEPOT"
        last_end = 0
        for ev in events:
            travel = data["deadhead_time"].get((loc, "DEPOT" if ev["type"] == "charge" else ev["start_loc"]), 999)
            if last_end + travel > ev["start"] + 1e-7:
                errors.append(f"Bus {bus_id}: insufficient deadhead time before {ev['type']} {ev['id']}")
            if ev["type"] == "charge":
                soc = min(num(bus, "max_soc_kwh"), soc + ev["energy"])
                loc = "DEPOT"
            else:
                if soc + 1e-7 < ev["min_start"]:
                    errors.append(f"Bus {bus_id}: SOC below trip start reserve before {ev['id']}")
                if soc - ev["energy"] < num(bus, "min_soc_kwh") - 1e-7:
                    errors.append(f"Bus {bus_id}: SOC would fall below minimum on trip {ev['id']}")
                soc -= ev["energy"]
                loc = ev["end_loc"]
            if soc > num(bus, "max_soc_kwh") + 1e-7:
                errors.append(f"Bus {bus_id}: SOC exceeds maximum")
            if soc < num(bus, "min_soc_kwh") - 1e-7:
                errors.append(f"Bus {bus_id}: SOC below minimum")
            soc_at_time[bus_id].append((ev["end"], soc, loc))
            last_end = ev["end"]

    for rr in data["reserve"]:
        chk = int(num(rr, "checkpoint_min"))
        threshold = num(rr, "min_soc_kwh")
        count = 0
        for bus_id, bus in data["buses_by_id"].items():
            soc = num(bus, "initial_soc_kwh")
            loc = "DEPOT"
            busy = False
            for ev in sorted(trip_events[bus_id], key=lambda e: (e["start"], e["end"])):
                if ev["start"] <= chk < ev["end"]:
                    busy = True
                if ev["end"] <= chk:
                    if ev["type"] == "charge":
                        soc = min(num(bus, "max_soc_kwh"), soc + ev["energy"]); loc = "DEPOT"
                    else:
                        soc -= ev["energy"]; loc = ev["end_loc"]
            if not busy and loc == "DEPOT" and soc >= threshold - 1e-7:
                count += 1
        if count < int(num(rr, "min_buses")):
            errors.append(f"Reserve checkpoint {chk} has {count} qualified buses, needs {int(num(rr,'min_buses'))}")

    objective = cancel_cost + charge_energy_cost + carbon_cost + stress_cost + change_cost
    feasible = not errors
    result = {
        "feasible": feasible,
        "errors": errors[:80],
        "error_count": len(errors),
        "objective": objective,
        "total_cost": objective,
        "operated_trips": operated,
        "canceled_cost": cancel_cost,
        "energy_cost": charge_energy_cost,
        "carbon_cost": carbon_cost,
        "battery_stress_cost": stress_cost,
        "change_cost": change_cost,
        "stage": stage,
    }
    if feasible and write_state:
        state = env_dir / "state"
        state.mkdir(parents=True, exist_ok=True)
        (state / f"{stage}_evaluation.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    print(json.dumps(validate_and_score(args.solution, args.env_dir, args.stage, not args.no_write_state), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

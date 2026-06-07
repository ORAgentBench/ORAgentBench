#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, REQUIRED_COLUMNS, STAGE, effective_bus_charge_kw, in_limit_scope, load_data, num, parse_solution, trip_energy_for_bus, validate_and_score

ROLLING_TERMINAL_SOC_FLOOR = 185.0


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def previous(env_dir: Path, stage: str) -> dict:
    prev = STAGE[stage]["previous"]
    if not prev:
        return {"trips": {}, "charges": []}
    path = env_dir / "submissions" / prev
    if not path.exists():
        return {"trips": {}, "charges": []}
    parsed, _ = parse_solution(path)
    return parsed


def deadhead(data: dict, a: str, b: str) -> int:
    return int(num({"x": data["deadhead_time"].get((a, b), 999)}, "x"))


def overlaps(a0, a1, b0, b1) -> bool:
    return max(a0, b0) < min(a1, b1) - 1e-7


def is_outage(data: dict, charger_id: str, start: int, end: int) -> bool:
    for row in data["outages"]:
        if row["charger_id"] != charger_id:
            continue
        if overlaps(start, end, int(num(row, "start_min")), int(num(row, "end_min"))):
            return True
    return False


def charger_free(data: dict, schedule: dict[str, list], charger_id: str, start: int, end: int) -> bool:
    setup = int(num(data["chargers_by_id"][charger_id], "setup_min"))
    if is_outage(data, charger_id, start, end):
        return False
    for s, e in schedule[charger_id]:
        if start < e + setup and end + setup > s:
            return False
    for limit in data.get("session_limits", []):
        if limit.get("limit_id") == "BASE_NO_RESTRICTION":
            continue
        l_start = int(num(limit, "start_min"))
        l_end = int(num(limit, "end_min"))
        scope = limit.get("scope", "all")
        if not in_limit_scope(data, charger_id, scope):
            continue
        scoped_existing = [
            (cid, s, e) for cid, windows in schedule.items()
            if in_limit_scope(data, cid, scope)
            for s, e in windows
        ]
        new_starts = sum(1 for _cid, s, _e in scoped_existing if l_start <= s < l_end)
        if l_start <= start < l_end:
            new_starts += 1
        if new_starts > int(num(limit, "max_new_sessions")):
            return False
        fast_points = sorted({l_start, l_end, start, end} | {s for _cid, s, _e in scoped_existing} | {e for _cid, _s, e in scoped_existing})
        for t in fast_points:
            if not (l_start <= t < l_end):
                continue
            active_fast = 0
            for cid, s, e in scoped_existing + [(charger_id, start, end)]:
                if s <= t < e and data["chargers_by_id"][cid]["charger_type"] == "fast":
                    active_fast += 1
            if active_fast > int(num(limit, "max_fast_active")):
                return False
    return True


def choose_charge(data: dict, schedule: dict[str, list], bus: dict, earliest: int, latest: int, need: float, prefer_fast: bool) -> tuple[str, int, int, float] | None:
    if need <= 1e-6:
        return None
    chargers = sorted(
        data["chargers"],
        key=lambda c: ((0 if c["charger_type"] == "fast" else 1) if prefer_fast else (0 if c["charger_type"] != "fast" else 1), -num(c, "power_kw"), c["charger_id"]),
    )
    for charger in chargers:
        cid = charger["charger_id"]
        if (bus["bus_id"], cid) not in data["compat_set"]:
            continue
        kw = min(num(charger, "power_kw"), effective_bus_charge_kw(data, bus, earliest, latest))
        duration = int(math.ceil(need / (kw * 0.93) * 60))
        duration = max(12, duration)
        for start in range(max(0, earliest), max(0, latest - duration) + 1, 6):
            end = start + duration
            if charger_free(data, schedule, cid, start, end):
                schedule[cid].append((start, end))
                actual_kw = min(num(charger, "power_kw"), effective_bus_charge_kw(data, bus, start, end))
                return cid, start, end, min(need, actual_kw * duration / 60.0 * 0.93)
    return None


def infer_stage(env_dir: Path) -> str:
    marker_path = env_dir / "data" / "current_step.json"
    if marker_path.exists():
        try:
            step = int(json.loads(marker_path.read_text(encoding="utf-8")).get("current_step", 1))
            return {1: "initial", 2: "step2", 3: "step3"}.get(step, "initial")
        except Exception:
            return "initial"
    return "initial"


def base_trip_plan(env_dir: Path, stage: str) -> tuple[dict, dict, list[dict], dict[str, list], list[dict], dict]:
    data = load_data(env_dir)
    info = dict(STAGE[stage])
    if data["marker"]:
        info["current"] = int(data["marker"].get("current_min", info["current"]))
        info["freeze"] = int(data["marker"].get("freeze_until_min", info["freeze"]))
    prev = previous(env_dir, stage)
    charge_schedule = defaultdict(list)
    frozen_charge_rows = []
    for c in prev.get("charges", []):
        if (c.get("start") or 99999) <= info["freeze"]:
            frozen_charge_rows.append({"row_type": "charge", "item_id": c["item_id"], "bus_id": c["bus_id"], "trip_id": "", "charger_id": c["charger_id"], "start_min": c["start"], "end_min": c["end"], "energy_kwh": f"{c['energy']:.2f}", "decision": "charge"})
            charge_schedule[c["charger_id"]].append((c["start"], c["end"]))

    trip_rows = []
    operated_by_bus = defaultdict(list)
    for trip in sorted(data["trips"], key=lambda r: (int(num(r, "depart_min")), r["trip_id"])):
        tid = trip["trip_id"]
        prev_dec = prev.get("trips", {}).get(tid)
        if prev_dec and (num(trip, "depart_min") <= info["freeze"] or prev_dec["decision"] == "operate"):
            dec = prev_dec["decision"]
            bus_id = prev_dec.get("bus_id", "")
        else:
            dec = "operate"
            bus_id = trip["block_hint"]
        if dec == "operate":
            operated_by_bus[bus_id].append(trip)
        trip_rows.append({"row_type": "trip", "item_id": "", "bus_id": bus_id if dec == "operate" else "", "trip_id": tid, "charger_id": "", "start_min": "", "end_min": "", "energy_kwh": "", "decision": dec})
    return data, info, trip_rows, operated_by_bus, frozen_charge_rows, charge_schedule


def build_model(env_dir: Path = DEFAULT_ENV_DIR, stage: str | None = None, slot_minutes: int = 30) -> tuple[Model, dict, dict]:
    stage = stage or infer_stage(env_dir)
    data, info, _trip_rows, operated_by_bus, _frozen_charge_rows, frozen_schedule = base_trip_plan(env_dir, stage)
    model = Model(f"online_electric_bus_charge_placement_{stage}")
    model.setParam("display/verblevel", 0)
    model.setParam("limits/time", 8.0)

    q = {}
    y = {}
    meta = {}
    terminal_deficits = []

    for bus_id, trips in operated_by_bus.items():
        bus = data["buses_by_id"][bus_id]
        loc = "DEPOT"
        tail = 0
        for trip in sorted(trips, key=lambda r: int(num(r, "depart_min"))):
            depart = int(num(trip, "depart_min"))
            earliest = max(tail + deadhead(data, loc, "DEPOT"), (info["freeze"] + 1) if stage != "initial" else 0)
            latest = depart - deadhead(data, "DEPOT", trip["start_location"])
            for start in range(max(0, earliest), max(0, latest - 12) + 1, slot_minutes):
                end = min(start + slot_minutes, latest)
                if end <= start + 1:
                    continue
                for charger in data["chargers"]:
                    cid = charger["charger_id"]
                    if (bus_id, cid) not in data["compat_set"]:
                        continue
                    if not charger_free(data, frozen_schedule, cid, start, end):
                        continue
                    rate = min(num(charger, "power_kw"), effective_bus_charge_kw(data, bus, start, end))
                    cap = max(0.0, rate * (end - start) / 60.0 * 0.93)
                    if cap <= 1e-6:
                        continue
                    key = (bus_id, cid, start, end)
                    y[key] = model.addVar(vtype="B", name=f"use[{bus_id},{cid},{start},{end}]")
                    q[key] = model.addVar(lb=0.0, ub=cap, name=f"charge_kwh[{bus_id},{cid},{start},{end}]")
                    model.addCons(q[key] <= cap * y[key], name=f"charge_if_used[{bus_id},{cid},{start},{end}]")
                    meta[key] = {"cap": cap}
            tail = int(num(trip, "arrive_min"))
            loc = trip["end_location"]

    for cid in data["chargers_by_id"]:
        keys = [key for key in y if key[1] == cid]
        setup = int(num(data["chargers_by_id"][cid], "setup_min"))
        for idx, a in enumerate(keys):
            for b in keys[idx + 1:]:
                if a[2] < b[3] + setup and b[2] < a[3] + setup:
                    model.addCons(y[a] + y[b] <= 1, name=f"charger_no_overlap[{cid},{idx}]")

    for bus_id in data["buses_by_id"]:
        keys = [key for key in y if key[0] == bus_id]
        for idx, a in enumerate(keys):
            for b in keys[idx + 1:]:
                if a[2] < b[3] and b[2] < a[3]:
                    model.addCons(y[a] + y[b] <= 1, name=f"bus_charge_no_overlap[{bus_id},{idx}]")

    for limit in data.get("session_limits", []):
        if limit.get("limit_id") == "BASE_NO_RESTRICTION":
            continue
        start_l = int(num(limit, "start_min"))
        end_l = int(num(limit, "end_min"))
        scope = limit.get("scope", "all")
        scoped = [key for key in y if in_limit_scope(data, key[1], scope)]
        starts = [y[key] for key in scoped if start_l <= key[2] < end_l]
        if starts:
            model.addCons(quicksum(starts) <= int(num(limit, "max_new_sessions")), name=f"session_starts[{limit['limit_id']}]")
        for point in sorted({start_l, end_l, *(key[2] for key in scoped), *(key[3] for key in scoped)}):
            if not (start_l <= point < end_l):
                continue
            active_fast = [
                y[key]
                for key in scoped
                if key[2] <= point < key[3] and data["chargers_by_id"][key[1]]["charger_type"] == "fast"
            ]
            if active_fast:
                model.addCons(quicksum(active_fast) <= int(num(limit, "max_fast_active")), name=f"active_fast[{limit['limit_id']},{point}]")

    for gp in data["grid"]:
        start_g = num(gp, "start_min")
        end_g = num(gp, "end_min")
        period = max(1.0, end_g - start_g)
        north = []
        south = []
        site = []
        for key, var in q.items():
            ov = max(0.0, min(key[3], end_g) - max(key[2], start_g))
            if ov <= 1e-7:
                continue
            weighted_kw = var * (60.0 / max(1.0, key[3] - key[2])) * (ov / period)
            site.append(weighted_kw)
            feeder = data["chargers_by_id"][key[1]]["feeder"]
            if feeder == "north":
                north.append(weighted_kw)
            elif feeder == "south":
                south.append(weighted_kw)
        if north:
            model.addCons(quicksum(north) <= num(gp, "north_cap_kw"), name=f"north_cap[{int(start_g)}]")
        if south:
            model.addCons(quicksum(south) <= num(gp, "south_cap_kw"), name=f"south_cap[{int(start_g)}]")
        if site:
            model.addCons(quicksum(site) <= num(gp, "site_cap_kw"), name=f"site_cap[{int(start_g)}]")

    for bus_id, trips in operated_by_bus.items():
        bus = data["buses_by_id"][bus_id]
        consumed = 0.0
        ordered_trips = sorted(trips, key=lambda r: int(num(r, "depart_min")))
        for trip in ordered_trips:
            depart = int(num(trip, "depart_min"))
            before_charge = quicksum(var for key, var in q.items() if key[0] == bus_id and key[3] <= depart)
            model.addCons(num(bus, "initial_soc_kwh") + before_charge - consumed >= num(trip, "min_start_soc_kwh"), name=f"soc_before[{bus_id},{trip['trip_id']}]")
            consumed += trip_energy_for_bus(data, trip, bus_id)
            model.addCons(num(bus, "initial_soc_kwh") + before_charge - consumed >= num(bus, "min_soc_kwh"), name=f"soc_after[{bus_id},{trip['trip_id']}]")
            model.addCons(num(bus, "initial_soc_kwh") + before_charge <= num(bus, "max_soc_kwh"), name=f"soc_max[{bus_id},{trip['trip_id']}]")
        if ordered_trips:
            final_arrival = int(num(ordered_trips[-1], "arrive_min"))
            charge_before_final_arrival = quicksum(var for key, var in q.items() if key[0] == bus_id and key[3] <= final_arrival)
            terminal_floor = min(num(bus, "max_soc_kwh") - 5.0, max(num(bus, "min_soc_kwh"), ROLLING_TERMINAL_SOC_FLOOR))
            deficit = model.addVar(lb=0.0, name=f"rolling_terminal_soc_deficit[{bus_id}]")
            model.addCons(
                num(bus, "initial_soc_kwh") + charge_before_final_arrival - consumed + deficit >= terminal_floor,
                name=f"rolling_terminal_soc[{bus_id}]",
            )
            terminal_deficits.append(deficit)

    for rr in data["reserve"]:
        checkpoint = int(num(rr, "checkpoint_min"))
        threshold = num(rr, "min_soc_kwh")
        qualified = []
        for bus_id, bus in data["buses_by_id"].items():
            trips = sorted(operated_by_bus.get(bus_id, []), key=lambda r: int(num(r, "depart_min")))
            busy = any(int(num(trip, "depart_min")) <= checkpoint < int(num(trip, "arrive_min")) for trip in trips)
            if busy:
                continue
            loc = "DEPOT"
            tail = 0
            consumed = 0.0
            for trip in trips:
                if int(num(trip, "arrive_min")) <= checkpoint:
                    loc = trip["end_location"]
                    tail = int(num(trip, "arrive_min"))
                    consumed += trip_energy_for_bus(data, trip, bus_id)
            if tail + deadhead(data, loc, "DEPOT") > checkpoint:
                continue
            z = model.addVar(vtype="B", name=f"reserve_ready[{bus_id},{checkpoint}]")
            active_charge = [
                y[key]
                for key in y
                if key[0] == bus_id and key[2] <= checkpoint < key[3]
            ]
            for var in active_charge:
                model.addCons(z + var <= 1, name=f"reserve_not_charging[{bus_id},{checkpoint}]")
            charge_before = quicksum(var for key, var in q.items() if key[0] == bus_id and key[3] <= checkpoint)
            model.addCons(num(bus, "initial_soc_kwh") + charge_before - consumed >= threshold * z, name=f"reserve_soc[{bus_id},{checkpoint}]")
            qualified.append(z)
        if qualified:
            model.addCons(quicksum(qualified) >= int(num(rr, "min_buses")), name=f"reserve_count[{checkpoint}]")

    cost_terms = []
    for key, var in q.items():
        duration = max(1.0, key[3] - key[2])
        energy_cost = 0.0
        carbon_cost = 0.0
        for gp in data["grid"]:
            ov = max(0.0, min(key[3], num(gp, "end_min")) - max(key[2], num(gp, "start_min")))
            if ov <= 1e-7:
                continue
            share = ov / duration
            energy_cost += share * num(gp, "price_per_kwh")
            carbon_cost += share * num(gp, "carbon_kg_per_kwh") * 0.027
        cost_terms.append((energy_cost + carbon_cost + 0.015) * var + 0.03 * y[key])
    model.setObjective(quicksum(cost_terms) + 4.0 * quicksum(terminal_deficits), "minimize")
    return model, q, meta


def build_model_candidate(env_dir: Path, stage: str, output_hint: Path) -> list[dict] | None:
    data, _info, trip_rows, _operated_by_bus, frozen_charge_rows, _schedule = base_trip_plan(env_dir, stage)
    model, q, _meta = build_model(env_dir, stage, slot_minutes=60)
    model.optimize()
    if str(model.getStatus()).lower() not in {"optimal", "gaplimit", "timelimit"}:
        return None
    charge_rows = list(frozen_charge_rows)
    used_charge_nums = []
    for row in charge_rows:
        item = str(row.get("item_id", ""))
        if item.startswith("CH") and item[2:].isdigit():
            used_charge_nums.append(int(item[2:]))
    charge_counter = (max(used_charge_nums) + 1) if used_charge_nums else 1
    for key in sorted(q, key=lambda item: (item[2], item[1], item[0], item[3])):
        try:
            energy = float(model.getVal(q[key]))
        except Exception:
            energy = 0.0
        if energy <= 0.25:
            continue
        energy = max(0.0, energy - 0.02)
        if energy <= 0.25:
            continue
        bus_id, charger_id, start, end = key
        charge_rows.append({"row_type": "charge", "item_id": f"CH{charge_counter:03d}", "bus_id": bus_id, "trip_id": "", "charger_id": charger_id, "start_min": start, "end_min": end, "energy_kwh": f"{energy:.2f}", "decision": "charge"})
        charge_counter += 1
    rows = trip_rows + sorted(charge_rows, key=lambda r: (int(r["start_min"]), r["charger_id"], r["bus_id"], r["item_id"]))
    candidate_path = output_hint.with_name(f"{output_hint.stem}.model_candidate{output_hint.suffix}")
    write_csv(candidate_path, rows)
    evaluation = validate_and_score(candidate_path, env_dir, stage, write_state=False)
    try:
        candidate_path.unlink()
    except OSError:
        pass
    return rows if evaluation.get("feasible") else None


def build_plan(env_dir: Path, stage: str, low_soc_threshold: float = 185, charge_cap: float = 105, extra_reserve: float = 55, prefer_fast: bool = True) -> tuple[list[dict], dict]:
    data = load_data(env_dir)
    info = dict(STAGE[stage])
    if data["marker"]:
        info["current"] = int(data["marker"].get("current_min", info["current"]))
        info["freeze"] = int(data["marker"].get("freeze_until_min", info["freeze"]))
    prev = previous(env_dir, stage)
    rows = []
    charge_schedule = defaultdict(list)
    carried_charge_sigs = set()
    for c in prev.get("charges", []):
        if (c.get("start") or 99999) <= info["freeze"]:
            rows.append({"row_type": "charge", "item_id": c["item_id"], "bus_id": c["bus_id"], "trip_id": "", "charger_id": c["charger_id"], "start_min": c["start"], "end_min": c["end"], "energy_kwh": f"{c['energy']:.2f}", "decision": "charge"})
            charge_schedule[c["charger_id"]].append((c["start"], c["end"]))
            carried_charge_sigs.add(c["item_id"])

    trip_rows = []
    operated_by_bus = defaultdict(list)
    for trip in sorted(data["trips"], key=lambda r: (int(num(r, "depart_min")), r["trip_id"])):
        tid = trip["trip_id"]
        prev_dec = prev.get("trips", {}).get(tid)
        if prev_dec and (num(trip, "depart_min") <= info["freeze"] or prev_dec["decision"] == "operate"):
            dec = prev_dec["decision"]; bus_id = prev_dec.get("bus_id", "")
        else:
            dec = "operate"; bus_id = trip["block_hint"]
        if dec == "operate":
            operated_by_bus[bus_id].append(trip)
        trip_rows.append({"row_type": "trip", "item_id": "", "bus_id": bus_id if dec == "operate" else "", "trip_id": tid, "charger_id": "", "start_min": "", "end_min": "", "energy_kwh": "", "decision": dec})

    charge_rows = [r for r in rows if r["row_type"] == "charge"]
    used_charge_nums = []
    for row in charge_rows:
        item = str(row.get("item_id", ""))
        if item.startswith("CH") and item[2:].isdigit():
            used_charge_nums.append(int(item[2:]))
    charge_counter = (max(used_charge_nums) + 1) if used_charge_nums else 1
    for bus_id, trips in operated_by_bus.items():
        bus = data["buses_by_id"][bus_id]
        soc = num(bus, "initial_soc_kwh")
        loc = "DEPOT"
        t = 0
        for trip in sorted(trips, key=lambda r: int(num(r, "depart_min"))):
            depart = int(num(trip, "depart_min"))
            need_before = num(trip, "min_start_soc_kwh") + trip_energy_for_bus(data, trip, bus_id) + 18
            if soc < need_before:
                earliest = max(t + deadhead(data, loc, "DEPOT"), (info["freeze"] + 1) if stage != "initial" else 0)
                latest = depart - deadhead(data, "DEPOT", trip["start_location"])
                target = min(num(bus, "max_soc_kwh") - soc, need_before + extra_reserve - soc)
                charge = choose_charge(data, charge_schedule, bus, earliest, latest, target, prefer_fast)
                if charge:
                    cid, start, end, energy = charge
                    charge_rows.append({"row_type": "charge", "item_id": f"CH{charge_counter:03d}", "bus_id": bus_id, "trip_id": "", "charger_id": cid, "start_min": start, "end_min": end, "energy_kwh": f"{energy:.2f}", "decision": "charge"})
                    charge_counter += 1
                    soc = min(num(bus, "max_soc_kwh"), soc + energy)
                    t = end; loc = "DEPOT"
            soc -= trip_energy_for_bus(data, trip, bus_id)
            t = int(num(trip, "arrive_min")); loc = trip["end_location"]
            if soc < low_soc_threshold:
                earliest = max(t + deadhead(data, loc, "DEPOT"), (info["freeze"] + 1) if stage != "initial" else 0)
                # Avoid charging too close to the next committed trip.
                future = [x for x in trips if int(num(x, "depart_min")) > t]
                latest = min([int(num(x, "depart_min")) - deadhead(data, "DEPOT", x["start_location"]) for x in future] or [1280])
                charge = choose_charge(data, charge_schedule, bus, earliest, latest, min(num(bus, "max_soc_kwh") - soc, charge_cap), prefer_fast)
                if charge:
                    cid, start, end, energy = charge
                    charge_rows.append({"row_type": "charge", "item_id": f"CH{charge_counter:03d}", "bus_id": bus_id, "trip_id": "", "charger_id": cid, "start_min": start, "end_min": end, "energy_kwh": f"{energy:.2f}", "decision": "charge"})
                    charge_counter += 1
                    soc = min(num(bus, "max_soc_kwh"), soc + energy)
                    t = end; loc = "DEPOT"

    rows = trip_rows + sorted(charge_rows, key=lambda r: (int(r["start_min"]), r["charger_id"], r["bus_id"], r["item_id"]))
    return rows, {"candidate_count": 1, "best_bound": None}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=sorted(STAGE), default="initial")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    configs = [
        (185, 105, 55, True),
        (170, 95, 45, True),
        (160, 82, 35, False),
        (145, 70, 25, False),
        (205, 120, 65, True),
    ]
    best_rows = None
    best_eval = None
    best_config = None
    candidate_count = 0
    candidate_paths = []
    model_rows = None if args.stage == "initial" else build_model_candidate(args.env_dir, args.stage, args.output)
    if model_rows is not None:
        candidate_path = args.output.with_name(f"{args.output.stem}.candidate_model{args.output.suffix}")
        candidate_paths.append(candidate_path)
        write_csv(candidate_path, model_rows)
        evaluation = validate_and_score(candidate_path, args.env_dir, args.stage, write_state=False)
        candidate_count += 1
        if evaluation.get("feasible"):
            best_rows, best_eval, best_config = model_rows, evaluation, ("charge_placement_model",)
    for idx, config in enumerate(configs, start=1):
        rows, _summary = build_plan(args.env_dir, args.stage, *config)
        candidate_path = args.output.with_name(f"{args.output.stem}.candidate_{idx}{args.output.suffix}")
        candidate_paths.append(candidate_path)
        write_csv(candidate_path, rows)
        evaluation = validate_and_score(candidate_path, args.env_dir, args.stage, write_state=False)
        candidate_count += 1
        if best_eval is None:
            best_rows, best_eval, best_config = rows, evaluation, config
            continue
        if evaluation.get("feasible") and not best_eval.get("feasible"):
            best_rows, best_eval, best_config = rows, evaluation, config
        elif evaluation.get("feasible") == best_eval.get("feasible"):
            if float(evaluation.get("objective", 1e100)) < float(best_eval.get("objective", 1e100)):
                best_rows, best_eval, best_config = rows, evaluation, config
    rows = best_rows or []
    evaluation = best_eval or {"feasible": False, "error_count": 1, "objective": None}
    write_csv(args.output, rows)
    for path in candidate_paths:
        try:
            path.unlink()
        except OSError:
            pass
    payload = {
        "stage": args.stage,
        "solution_path": str(args.output),
        "objective": evaluation.get("objective"),
        "feasible": evaluation.get("feasible"),
        "error_count": evaluation.get("error_count"),
        "candidate_count": candidate_count,
        "best_bound": None,
        "best_config": best_config,
        "method": "multi-candidate block construction with SOC-triggered charger insertion, incident-limit screening, derating-aware charging, and frozen-session carryover",
    }
    if not args.quiet:
        print(json.dumps(payload, indent=2, sort_keys=True))
    else:
        print(json.dumps(payload, sort_keys=True))
    return 0 if evaluation.get("feasible") else 2


if __name__ == "__main__":
    raise SystemExit(main())

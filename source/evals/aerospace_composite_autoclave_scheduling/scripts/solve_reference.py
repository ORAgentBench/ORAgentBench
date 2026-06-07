#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    EPS,
    batch_duration,
    cooling_duration,
    evaluate,
    inspection_duration,
    integer,
    load_data,
    loading_duration,
    number,
    overlaps,
    part_dims,
    setup_required,
    truthy,
    zone_ok,
)


def eligible_autoclaves(data: dict[str, Any], recipe_id: str, part_ids: list[str]) -> list[str]:
    out = []
    for ac_id in data["autoclaves"]:
        row = data["eligibility"].get((ac_id, recipe_id))
        if row is None:
            continue
        ok = True
        for pid in part_ids:
            part = data["parts"][pid]
            if number(part["thickness_mm"]) > number(row["max_thickness_mm"]) + EPS:
                ok = False
            if truthy(part["requires_ultra_uniform"]) and not truthy(row["supports_ultra_uniform"]):
                ok = False
        if ok:
            out.append(ac_id)
    return out


def resource_ok(data: dict[str, Any], ac_id: str, part_ids: list[str]) -> bool:
    ac = data["autoclaves"][ac_id]
    recipe_id = data["parts"][part_ids[0]]["recipe_id"]
    rule = data["recipe_rules"][recipe_id]
    vac = sum(integer(data["parts"][pid]["vacuum_ports"]) for pid in part_ids)
    tc = sum(integer(data["parts"][pid]["thermocouples"]) for pid in part_ids)
    programs = {data["parts"][pid]["program_id"] for pid in part_ids}
    coupons = sum(integer(data["parts"][pid]["coupon_panels"]) for pid in part_ids)
    return (
        vac <= integer(ac["vacuum_ports"])
        and tc <= integer(ac["thermocouple_ports"])
        and len(part_ids) <= integer(rule["max_parts_per_batch"])
        and len(programs) <= integer(rule["max_programs_per_batch"])
        and coupons <= integer(rule["max_coupon_panels"])
    )


def placement_constraints_ok(data: dict[str, Any], ac_id: str, recipe_id: str, placed: list[dict[str, Any]]) -> bool:
    ac = data["autoclaves"][ac_id]
    chamber_w = number(ac["width_cm"])
    chamber_h = number(ac["height_cm"])
    rule = data["recipe_rules"][recipe_id]
    area = sum(row["width"] * row["height"] for row in placed)
    if area / (chamber_w * chamber_h) > number(rule["max_area_fraction"]) + EPS:
        return False
    side_vacuum = Counter({"left": 0, "right": 0})
    for row in placed:
        part = data["parts"][row["part_id"]]
        side = "left" if row["x"] + row["width"] / 2.0 <= chamber_w / 2.0 + EPS else "right"
        side_vacuum[side] += integer(part["vacuum_ports"])
    for side, demand in side_vacuum.items():
        limit = data["manifold_limits"].get((ac_id, side))
        if limit is not None and demand > limit:
            return False
    return True


def placement_candidates(part: dict[str, str], rotated: bool, chamber_w: float, chamber_h: float, placed: list[dict[str, Any]]) -> list[tuple[float, float]]:
    w, h = part_dims(part, rotated)
    xs = {0.0, max(0.0, chamber_w - w), max(0.0, (chamber_w - w) / 2.0), 28.0}
    ys = {0.0, max(0.0, chamber_h - h), max(0.0, (chamber_h - h) / 2.0), 28.0}
    for p in placed:
        xs.add(p["x"] + p["width"])
        xs.add(p["x"])
        ys.add(p["y"] + p["height"])
        ys.add(p["y"])
    candidates = []
    for y in sorted(ys):
        for x in sorted(xs):
            if x < -EPS or y < -EPS or x + w > chamber_w + EPS or y + h > chamber_h + EPS:
                continue
            if not zone_ok(part, x, y, w, h, chamber_w, chamber_h):
                continue
            candidates.append((x, y))
    return candidates


def pack_parts(data: dict[str, Any], ac_id: str, part_ids: list[str]) -> list[dict[str, Any]] | None:
    ac = data["autoclaves"][ac_id]
    recipe_id = data["parts"][part_ids[0]]["recipe_id"]
    chamber_w = number(ac["width_cm"])
    chamber_h = number(ac["height_cm"])
    order = sorted(
        part_ids,
        key=lambda pid: (
            0 if data["parts"][pid]["preferred_zone"] == "center" else 1,
            -number(data["parts"][pid]["width_cm"]) * number(data["parts"][pid]["height_cm"]),
            pid,
        ),
    )
    placed: list[dict[str, Any]] = []
    for pid in order:
        part = data["parts"][pid]
        rotations = [False, True] if truthy(part["rotate_ok"]) else [False]
        best = None
        for rotated in rotations:
            w, h = part_dims(part, rotated)
            for x, y in placement_candidates(part, rotated, chamber_w, chamber_h, placed):
                conflict = False
                for other in placed:
                    if overlaps(x, x + w, other["x"], other["x"] + other["width"]) and overlaps(y, y + h, other["y"], other["y"] + other["height"]):
                        conflict = True
                        break
                if conflict:
                    continue
                candidate = {"part_id": pid, "x_cm": round(x, 3), "y_cm": round(y, 3), "rotated": rotated, "x": x, "y": y, "width": w, "height": h}
                if not placement_constraints_ok(data, ac_id, recipe_id, placed + [candidate]):
                    continue
                left_load = sum(
                    integer(data["parts"][row["part_id"]]["vacuum_ports"])
                    for row in placed + [candidate]
                    if row["x"] + row["width"] / 2.0 <= chamber_w / 2.0 + EPS
                )
                right_load = sum(
                    integer(data["parts"][row["part_id"]]["vacuum_ports"])
                    for row in placed + [candidate]
                    if row["x"] + row["width"] / 2.0 > chamber_w / 2.0 + EPS
                )
                score = (abs(left_load - right_load), y + h, x + w, y, x, 1 if rotated else 0)
                if best is None or score < best[0]:
                    best = (score, candidate)
        if best is None:
            return None
        placed.append(best[1])
    return [{"part_id": p["part_id"], "x_cm": p["x_cm"], "y_cm": p["y_cm"], "rotated": p["rotated"]} for p in placed]


def packable_on_any(data: dict[str, Any], recipe_id: str, part_ids: list[str]) -> bool:
    for ac_id in eligible_autoclaves(data, recipe_id, part_ids):
        if resource_ok(data, ac_id, part_ids) and pack_parts(data, ac_id, part_ids) is not None:
            return True
    return False


def build_batches(data: dict[str, Any], sort_name: str, max_batch_size: int) -> list[list[str]]:
    by_recipe: dict[str, list[str]] = defaultdict(list)
    for pid, part in data["parts"].items():
        by_recipe[part["recipe_id"]].append(pid)
    def key(pid: str):
        p = data["parts"][pid]
        area = number(p["width_cm"]) * number(p["height_cm"])
        expiry = number(p["release_min"]) + number(p["max_out_time_min"])
        if sort_name == "expiry":
            return (expiry, number(p["due_min"]), -area, pid)
        if sort_name == "due":
            return (number(p["due_min"]), expiry, -number(p["priority_weight"]), pid)
        if sort_name == "priority":
            return (-number(p["priority_weight"]), number(p["due_min"]), expiry, pid)
        if sort_name == "area":
            return (-area, expiry, number(p["due_min"]), pid)
        return (number(p["release_min"]), expiry, number(p["due_min"]), pid)
    batches: list[list[str]] = []
    for recipe_id, part_ids in sorted(by_recipe.items()):
        remaining = sorted(part_ids, key=key)
        while remaining:
            current = [remaining.pop(0)]
            changed = True
            while changed and len(current) < max_batch_size:
                changed = False
                best_idx = None
                best_key = None
                for idx, pid in enumerate(remaining):
                    candidate = current + [pid]
                    max_release = max(number(data["parts"][p]["release_min"]) for p in candidate)
                    min_expiry = min(number(data["parts"][p]["release_min"]) + number(data["parts"][p]["max_out_time_min"]) for p in candidate)
                    if max_release > min_expiry + EPS:
                        continue
                    if not packable_on_any(data, recipe_id, candidate):
                        continue
                    cand_key = key(pid)
                    if best_key is None or cand_key < best_key:
                        best_key = cand_key
                        best_idx = idx
                if best_idx is not None:
                    current.append(remaining.pop(best_idx))
                    changed = True
            batches.append(current)
    return batches


def calendar_capacity_ok(rows: list[dict[str, str]], intervals: list[tuple[float, float]]) -> bool:
    points = set()
    for start, end in intervals:
        points.add(start); points.add(end)
    for row in rows:
        points.add(number(row["start_min"])); points.add(number(row["end_min"]))
    for a, b in zip(sorted(points), sorted(points)[1:]):
        if b <= a + EPS:
            continue
        mid = (a + b) / 2.0
        active = sum(1 for s, e in intervals if s <= mid + EPS and mid <= e - EPS)
        if not active:
            continue
        cap = 0
        for row in rows:
            if number(row["start_min"]) <= mid + EPS and mid <= number(row["end_min"]) + EPS:
                cap = integer(row["capacity"])
                break
        if active > cap:
            return False
    return True


def interval_resource_feasible(data: dict[str, Any], scheduled: list[dict[str, Any]], candidate: dict[str, Any]) -> bool:
    intervals = scheduled + [candidate]
    # Fixture pools.
    for fixture, row in data["fixtures"].items():
        points = set()
        active_intervals = []
        for batch in intervals:
            count = sum(1 for pid in batch["part_ids"] if data["parts"][pid]["fixture_type"] == fixture)
            for _ in range(count):
                active_intervals.append((batch["start"], batch["end"]))
                points.add(batch["start"]); points.add(batch["end"])
        for a, b in zip(sorted(points), sorted(points)[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = sum(1 for s, e in active_intervals if s <= mid + EPS and mid <= e - EPS)
            if active > integer(row["capacity"]):
                return False
    # Loading crews by skill and calendar.
    for skill in {row["skill"] for row in data["operators"]}:
        load_intervals = []
        for batch in intervals:
            ac = data["autoclaves"][batch["autoclave_id"]]
            if ac["operator_skill"] != skill:
                continue
            load_intervals.append((batch["start"], batch["start"] + loading_duration(data, batch["recipe_id"], len(batch["part_ids"]))))
        points = set()
        for s, e in load_intervals:
            points.add(s); points.add(e)
        for row in data["operators"]:
            if row["skill"] == skill:
                points.add(number(row["start_min"])); points.add(number(row["end_min"]))
        for a, b in zip(sorted(points), sorted(points)[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = sum(1 for s, e in load_intervals if s <= mid + EPS and mid <= e - EPS)
            if not active:
                continue
            cap = 0
            for row in data["operators"]:
                if row["skill"] == skill and number(row["start_min"]) <= mid + EPS and mid <= number(row["end_min"]) + EPS:
                    cap = integer(row["capacity"])
                    break
            if active > cap:
                return False
    # Peak-power active autoclave caps.
    for row in data["energy"]:
        s = number(row["start_min"]); e = number(row["end_min"])
        cap = integer(row["max_active_autoclaves"])
        points = {s, e}
        for batch in intervals:
            if overlaps(batch["start"], batch["end"], s, e):
                points.add(max(s, batch["start"])); points.add(min(e, batch["end"]))
        for a, b in zip(sorted(points), sorted(points)[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = sum(1 for batch in intervals if batch["start"] <= mid + EPS and mid <= batch["end"] - EPS)
            if active > cap:
                return False
    horizon = number(data["config"]["planning_horizon_min"])
    cooling_intervals = []
    inspection_intervals = []
    for batch in intervals:
        cool_start = batch["end"]
        cool_end = cool_start + cooling_duration(data, batch)
        if cool_end > horizon + EPS:
            return False
        cooling_intervals.append((cool_start, cool_end))
        inspect_min = inspection_duration(data, batch)
        if inspect_min > EPS:
            inspect_end = cool_end + inspect_min
            if inspect_end > horizon + EPS:
                return False
            inspection_intervals.append((cool_end, inspect_end))
    if not calendar_capacity_ok(data["cooling"], cooling_intervals):
        return False
    inspection_rows = [row for row in data["inspection"] if row.get("resource") == "ndt_cell"]
    if not calendar_capacity_ok(inspection_rows, inspection_intervals):
        return False
    return True


def timeline_feasible(data: dict[str, Any], scheduled: list[dict[str, Any]], candidate: dict[str, Any]) -> bool:
    ac_id = candidate["autoclave_id"]
    for row in data["maintenance"]:
        if row["autoclave_id"] == ac_id and overlaps(candidate["start"], candidate["end"], number(row["start_min"]), number(row["end_min"])):
            return False
    for batch in scheduled:
        if batch["autoclave_id"] != ac_id:
            continue
        if overlaps(candidate["start"], candidate["end"], batch["start"], batch["end"]):
            return False
        if candidate["start"] >= batch["end"] - EPS:
            if candidate["start"] < batch["end"] + setup_required(data, batch["recipe_id"], candidate["recipe_id"]) - EPS:
                return False
        elif batch["start"] >= candidate["end"] - EPS:
            if batch["start"] < candidate["end"] + setup_required(data, candidate["recipe_id"], batch["recipe_id"]) - EPS:
                return False
    return True


def schedule_batches(data: dict[str, Any], batch_parts: list[list[str]], autoclave_mode: str, order_mode: str) -> dict[str, Any] | None:
    def batch_key(part_ids: list[str]):
        vals = [data["parts"][pid] for pid in part_ids]
        expiry = min(number(p["release_min"]) + number(p["max_out_time_min"]) for p in vals)
        due = min(number(p["due_min"]) for p in vals)
        rel = max(number(p["release_min"]) for p in vals)
        pr = max(number(p["priority_weight"]) for p in vals)
        area = sum(number(p["width_cm"]) * number(p["height_cm"]) for p in vals)
        if order_mode == "due":
            return (due, expiry, rel, -area)
        if order_mode == "priority":
            return (-pr, due, expiry, rel)
        return (expiry, due, rel, -area)
    scheduled: list[dict[str, Any]] = []
    solution_batches: list[dict[str, Any]] = []
    for idx, part_ids in enumerate(sorted(batch_parts, key=batch_key), start=1):
        recipe_id = data["parts"][part_ids[0]]["recipe_id"]
        acs = [ac for ac in eligible_autoclaves(data, recipe_id, part_ids) if resource_ok(data, ac, part_ids) and pack_parts(data, ac, part_ids) is not None]
        if autoclave_mode == "largest":
            acs.sort(key=lambda ac: -(number(data["autoclaves"][ac]["width_cm"]) * number(data["autoclaves"][ac]["height_cm"])))
        elif autoclave_mode == "energy":
            acs.sort(key=lambda ac: number(data["autoclaves"][ac]["energy_kw"]))
        else:
            acs.sort(key=lambda ac: batch_duration(data, recipe_id, ac, part_ids))
        if not acs:
            return None
        earliest = max(number(data["parts"][pid]["release_min"]) for pid in part_ids)
        latest = min(number(data["parts"][pid]["release_min"]) + number(data["parts"][pid]["max_out_time_min"]) for pid in part_ids)
        best = None
        for ac_id in acs:
            placements = pack_parts(data, ac_id, part_ids)
            if placements is None:
                continue
            start = math.ceil(earliest / 10.0) * 10.0
            while start <= latest + EPS:
                duration = batch_duration(data, recipe_id, ac_id, part_ids)
                cand = {"batch_id": f"B{idx:03d}", "autoclave_id": ac_id, "recipe_id": recipe_id, "start": start, "end": start + duration, "part_ids": part_ids}
                if timeline_feasible(data, scheduled, cand) and interval_resource_feasible(data, scheduled, cand):
                    # Prefer earlier finish, lower tariff exposure, and smaller autoclave when tied.
                    energy_rank = number(data["autoclaves"][ac_id]["energy_kw"])
                    score = (cand["end"], start, energy_rank)
                    if best is None or score < best[0]:
                        best = (score, cand, placements)
                    break
                start += 10.0
        if best is None:
            return None
        _, cand, placements = best
        scheduled.append(cand)
        solution_batches.append({
            "batch_id": cand["batch_id"],
            "autoclave_id": cand["autoclave_id"],
            "recipe_id": cand["recipe_id"],
            "start_min": round(cand["start"], 3),
            "parts": placements,
        })
    return {"batches": sorted(solution_batches, key=lambda row: (row["start_min"], row["autoclave_id"], row["batch_id"]))}


def build_solution(data: dict[str, Any], env_dir: Path, time_limit: float) -> tuple[dict[str, Any], dict[str, Any]]:
    started = time.time()
    best_solution = None
    best_eval = None
    candidate_count = 0
    strategies = ["expiry", "due", "priority", "area", "release"]
    batch_sizes = [8, 7, 6, 5, 4, 3]
    ac_modes = ["fastest", "energy", "largest"]
    order_modes = ["expiry", "due", "priority"]
    temp_path = Path("/tmp/aerospace_composite_autoclave_candidate.json")
    for sort_name in strategies:
        for batch_size in batch_sizes:
            batch_parts = build_batches(data, sort_name, batch_size)
            for ac_mode in ac_modes:
                for order_mode in order_modes:
                    if time.time() - started > max(5.0, time_limit - 2.0):
                        break
                    candidate_count += 1
                    solution = schedule_batches(data, batch_parts, ac_mode, order_mode)
                    if solution is None:
                        continue
                    temp_path.write_text(json.dumps(solution), encoding="utf-8")
                    evaluation = evaluate(temp_path, env_dir)
                    if not evaluation.get("feasible"):
                        continue
                    if best_eval is None or evaluation["objective"] < best_eval["objective"]:
                        best_solution = solution
                        best_eval = evaluation
    if best_solution is None or best_eval is None:
        raise RuntimeError("No feasible heuristic schedule found")
    summary = {
        "method": "multi_start_batch_pack_schedule_repair",
        "candidate_count": candidate_count,
        "best_bound": None,
        "objective": best_eval["objective"],
        "batch_count": best_eval["batch_count"],
        "scheduled_parts": best_eval["scheduled_parts"],
        "time_limit_seconds": time_limit,
        "elapsed_seconds": time.time() - started,
        "status": "heuristic_solution_written",
    }
    return best_solution, summary


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/aerospace_composite_autoclave_solution.json"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    data = load_data(args.env_dir)
    solution, summary = build_solution(data, args.env_dir, args.time_limit)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(solution, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    summary.update({"solution_path": str(args.output), "mip_gap": args.mip_gap})
    print(json.dumps(summary, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

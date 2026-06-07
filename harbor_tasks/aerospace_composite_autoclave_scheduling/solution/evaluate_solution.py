#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

ENV_NAME = "aerospace_composite_autoclave_scheduling"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-6


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def number(value: Any, default: float | None = None) -> float:
    if value in (None, ""):
        if default is None:
            raise ValueError("missing numeric value")
        return default
    return float(value)


def integer(value: Any) -> int:
    return int(float(value))


def truthy(value: Any) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "y"}


def overlaps(a_start: float, a_end: float, b_start: float, b_end: float) -> bool:
    return a_start < b_end - EPS and b_start < a_end - EPS


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    parts = {row["part_id"]: row for row in read_csv(data_dir / "parts.csv")}
    autoclaves = {row["autoclave_id"]: row for row in read_csv(data_dir / "autoclaves.csv")}
    recipes = {row["recipe_id"]: row for row in read_csv(data_dir / "recipes.csv")}
    eligibility = {
        (row["autoclave_id"], row["recipe_id"]): row
        for row in read_csv(data_dir / "autoclave_recipe_eligibility.csv")
    }
    fixtures = {row["fixture_type"]: row for row in read_csv(data_dir / "fixtures.csv")}
    setup_times = {
        (row["from_resin_family"], row["to_resin_family"]): number(row["setup_min"])
        for row in read_csv(data_dir / "setup_times.csv")
    }
    recipe_rules = {row["recipe_id"]: row for row in read_csv(data_dir / "recipe_batch_rules.csv")}
    manifold_limits = {
        (row["autoclave_id"], row["side"]): integer(row["max_vacuum_ports"])
        for row in read_csv(data_dir / "vacuum_manifold_limits.csv")
    }
    return {
        "config": config,
        "parts": parts,
        "autoclaves": autoclaves,
        "recipes": recipes,
        "eligibility": eligibility,
        "fixtures": fixtures,
        "setup_times": setup_times,
        "recipe_rules": recipe_rules,
        "manifold_limits": manifold_limits,
        "maintenance": read_csv(data_dir / "maintenance_windows.csv"),
        "operators": read_csv(data_dir / "operator_calendar.csv"),
        "energy": read_csv(data_dir / "energy_tariffs.csv"),
        "cooling": read_csv(data_dir / "cooling_lane_capacity.csv"),
        "inspection": read_csv(data_dir / "post_cure_inspection_capacity.csv"),
        "programs": read_csv(data_dir / "program_commitments.csv"),
    }


def part_dims(part: dict[str, str], rotated: bool) -> tuple[float, float]:
    width = number(part["width_cm"])
    height = number(part["height_cm"])
    return (height, width) if rotated else (width, height)


def zone_ok(part: dict[str, str], x: float, y: float, width: float, height: float, chamber_w: float, chamber_h: float) -> bool:
    zone = str(part.get("preferred_zone", "any")).strip().lower()
    if zone == "any":
        return True
    if zone == "edge":
        return x <= 15 + EPS or y <= 15 + EPS or x + width >= chamber_w - 15 - EPS or y + height >= chamber_h - 15 - EPS
    if zone == "center":
        margin = min(28.0, 0.10 * min(chamber_w, chamber_h))
        return x >= margin - EPS and y >= margin - EPS and x + width <= chamber_w - margin + EPS and y + height <= chamber_h - margin + EPS
    return True


def batch_duration(data: dict[str, Any], recipe_id: str, autoclave_id: str, part_ids: list[str]) -> float:
    recipe = data["recipes"][recipe_id]
    eligibility = data["eligibility"][(autoclave_id, recipe_id)]
    total_area = sum(number(data["parts"][pid]["width_cm"]) * number(data["parts"][pid]["height_cm"]) for pid in part_ids)
    tech_setup = 0.022 * (total_area / 100.0) + 0.45 * len(part_ids)
    return (
        number(recipe["load_fixed_min"])
        + number(recipe["load_per_part_min"]) * len(part_ids)
        + number(recipe["cure_min"]) * number(eligibility["process_multiplier"])
        + tech_setup
        + number(recipe["unload_min"])
    )


def loading_duration(data: dict[str, Any], recipe_id: str, part_count: int) -> float:
    recipe = data["recipes"][recipe_id]
    return number(recipe["load_fixed_min"]) + number(recipe["load_per_part_min"]) * part_count


def cooling_duration(data: dict[str, Any], batch: dict[str, Any]) -> float:
    rule = data["recipe_rules"][batch["recipe_id"]]
    slow_count = sum(1 for pid in batch["part_ids"] if data["parts"][pid]["cooling_class"] == "slow")
    fragile_count = sum(1 for pid in batch["part_ids"] if data["parts"][pid]["cooling_class"] == "fragile")
    return number(rule["cooling_fixed_min"]) + number(rule["cooling_per_part_min"]) * len(batch["part_ids"]) + 8.0 * slow_count + 5.0 * fragile_count


def inspection_duration(data: dict[str, Any], batch: dict[str, Any]) -> float:
    inspected = [pid for pid in batch["part_ids"] if truthy(data["parts"][pid]["ndt_required"])]
    if not inspected:
        return 0.0
    rule = data["recipe_rules"][batch["recipe_id"]]
    coupon_panels = sum(integer(data["parts"][pid]["coupon_panels"]) for pid in batch["part_ids"])
    return (
        number(rule["ndt_minutes_fixed"])
        + number(rule["ndt_minutes_per_part"]) * len(inspected)
        + number(data["config"]["coupon_panel_inspection_minutes"]) * coupon_panels
    )


def parse_solution(path: Path, data: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return [], [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict) or not isinstance(payload.get("batches"), list):
        return [], ["Solution JSON must contain a batches list"]
    batches: list[dict[str, Any]] = []
    batch_ids: set[str] = set()
    seen_parts: set[str] = set()
    for idx, raw in enumerate(payload["batches"]):
        if not isinstance(raw, dict):
            errors.append(f"batches[{idx}] must be an object")
            continue
        batch_id = str(raw.get("batch_id", "")).strip()
        if not batch_id:
            errors.append(f"batches[{idx}] is missing batch_id")
            continue
        if batch_id in batch_ids:
            errors.append(f"Duplicate batch_id {batch_id}")
            continue
        batch_ids.add(batch_id)
        autoclave_id = str(raw.get("autoclave_id", "")).strip()
        recipe_id = str(raw.get("recipe_id", "")).strip()
        if autoclave_id not in data["autoclaves"]:
            errors.append(f"{batch_id}: unknown autoclave_id {autoclave_id}")
            continue
        if recipe_id not in data["recipes"]:
            errors.append(f"{batch_id}: unknown recipe_id {recipe_id}")
            continue
        if (autoclave_id, recipe_id) not in data["eligibility"]:
            errors.append(f"{batch_id}: autoclave {autoclave_id} is not eligible for recipe {recipe_id}")
            continue
        try:
            start = float(raw.get("start_min"))
        except Exception:
            errors.append(f"{batch_id}: start_min must be numeric")
            continue
        if not math.isfinite(start) or start < -EPS:
            errors.append(f"{batch_id}: invalid start_min")
            continue
        raw_parts = raw.get("parts")
        if not isinstance(raw_parts, list) or not raw_parts:
            errors.append(f"{batch_id}: parts must be a nonempty list")
            continue
        placements: list[dict[str, Any]] = []
        part_ids: list[str] = []
        local_seen: set[str] = set()
        for j, placement in enumerate(raw_parts):
            if not isinstance(placement, dict):
                errors.append(f"{batch_id}: parts[{j}] must be an object")
                continue
            part_id = str(placement.get("part_id", "")).strip()
            if part_id not in data["parts"]:
                errors.append(f"{batch_id}: unknown part_id {part_id}")
                continue
            if part_id in local_seen:
                errors.append(f"{batch_id}: duplicate part {part_id} inside batch")
                continue
            if part_id in seen_parts:
                errors.append(f"{batch_id}: part {part_id} appears in multiple batches")
                continue
            part = data["parts"][part_id]
            if part["recipe_id"] != recipe_id:
                errors.append(f"{batch_id}: part {part_id} has recipe {part['recipe_id']} not {recipe_id}")
            rotated = bool(placement.get("rotated", False))
            if rotated and not truthy(part["rotate_ok"]):
                errors.append(f"{batch_id}: part {part_id} is not rotation-approved")
            try:
                x = float(placement.get("x_cm"))
                y = float(placement.get("y_cm"))
            except Exception:
                errors.append(f"{batch_id}: part {part_id} has nonnumeric coordinates")
                continue
            if not (math.isfinite(x) and math.isfinite(y)):
                errors.append(f"{batch_id}: part {part_id} has invalid coordinates")
                continue
            local_seen.add(part_id)
            seen_parts.add(part_id)
            part_ids.append(part_id)
            width, height = part_dims(part, rotated)
            placements.append({"part_id": part_id, "x": x, "y": y, "width": width, "height": height, "rotated": rotated})
        if not part_ids:
            continue
        duration = batch_duration(data, recipe_id, autoclave_id, part_ids)
        batches.append({
            "batch_id": batch_id,
            "autoclave_id": autoclave_id,
            "recipe_id": recipe_id,
            "start": start,
            "end": start + duration,
            "duration": duration,
            "part_ids": part_ids,
            "placements": placements,
        })
    missing = sorted(set(data["parts"]) - seen_parts)
    if missing:
        errors.append(f"Missing {len(missing)} parts: {', '.join(missing[:10])}")
    return batches, errors


def check_batch_content(data: dict[str, Any], batches: list[dict[str, Any]], errors: list[str]) -> None:
    horizon = number(data["config"]["planning_horizon_min"])
    for batch in batches:
        ac = data["autoclaves"][batch["autoclave_id"]]
        eligibility = data["eligibility"][(batch["autoclave_id"], batch["recipe_id"])]
        chamber_w = number(ac["width_cm"])
        chamber_h = number(ac["height_cm"])
        if batch["end"] > horizon + EPS:
            errors.append(f"{batch['batch_id']}: ends outside planning horizon")
        vac = 0
        tc = 0
        side_vacuum = Counter({"left": 0, "right": 0})
        batch_area = 0.0
        coupon_panels = 0
        programs = set()
        for placement in batch["placements"]:
            part = data["parts"][placement["part_id"]]
            programs.add(part["program_id"])
            if number(part["thickness_mm"]) > number(eligibility["max_thickness_mm"]) + EPS:
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} exceeds thickness limit on {batch['autoclave_id']}")
            if truthy(part["requires_ultra_uniform"]) and not truthy(eligibility["supports_ultra_uniform"]):
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} requires ultra-uniform autoclave capability")
            release = number(part["release_min"])
            expiry = release + number(part["max_out_time_min"])
            if batch["start"] < release - EPS:
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} starts before release")
            if batch["start"] > expiry + EPS:
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} violates out-time limit")
            x, y, w, h = placement["x"], placement["y"], placement["width"], placement["height"]
            if x < -EPS or y < -EPS or x + w > chamber_w + EPS or y + h > chamber_h + EPS:
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} lies outside chamber boundary")
            if not zone_ok(part, x, y, w, h, chamber_w, chamber_h):
                errors.append(f"{batch['batch_id']}: part {placement['part_id']} violates preferred placement zone {part['preferred_zone']}")
            vac += integer(part["vacuum_ports"])
            tc += integer(part["thermocouples"])
            side = "left" if x + w / 2.0 <= chamber_w / 2.0 + EPS else "right"
            side_vacuum[side] += integer(part["vacuum_ports"])
            batch_area += w * h
            coupon_panels += integer(part["coupon_panels"])
        if vac > integer(ac["vacuum_ports"]):
            errors.append(f"{batch['batch_id']}: vacuum port demand {vac} exceeds capacity {ac['vacuum_ports']}")
        if tc > integer(ac["thermocouple_ports"]):
            errors.append(f"{batch['batch_id']}: thermocouple demand {tc} exceeds capacity {ac['thermocouple_ports']}")
        for side, demand in side_vacuum.items():
            limit = data["manifold_limits"].get((batch["autoclave_id"], side))
            if limit is not None and demand > limit:
                errors.append(f"{batch['batch_id']}: {side} vacuum manifold demand {demand} exceeds limit {limit}")
        rule = data["recipe_rules"][batch["recipe_id"]]
        if len(batch["part_ids"]) > integer(rule["max_parts_per_batch"]):
            errors.append(f"{batch['batch_id']}: part count exceeds recipe batch limit")
        area_fraction = batch_area / (chamber_w * chamber_h)
        if area_fraction > number(rule["max_area_fraction"]) + EPS:
            errors.append(f"{batch['batch_id']}: chamber area fraction {area_fraction:.3f} exceeds recipe limit {rule['max_area_fraction']}")
        if len(programs) > integer(rule["max_programs_per_batch"]):
            errors.append(f"{batch['batch_id']}: mixes {len(programs)} programs, above recipe limit {rule['max_programs_per_batch']}")
        if coupon_panels > integer(rule["max_coupon_panels"]):
            errors.append(f"{batch['batch_id']}: coupon panel load {coupon_panels} exceeds recipe limit {rule['max_coupon_panels']}")
        for i, p1 in enumerate(batch["placements"]):
            for p2 in batch["placements"][i+1:]:
                if overlaps(p1["x"], p1["x"] + p1["width"], p2["x"], p2["x"] + p2["width"]) and overlaps(p1["y"], p1["y"] + p1["height"], p2["y"], p2["y"] + p2["height"]):
                    errors.append(f"{batch['batch_id']}: parts {p1['part_id']} and {p2['part_id']} overlap")


def setup_required(data: dict[str, Any], previous_recipe: str, next_recipe: str) -> float:
    prev_family = data["recipes"][previous_recipe]["resin_family"]
    next_family = data["recipes"][next_recipe]["resin_family"]
    return data["setup_times"].get((prev_family, next_family), 0.0)


def check_autoclave_timeline(data: dict[str, Any], batches: list[dict[str, Any]], errors: list[str]) -> float:
    setup_penalty = 0.0
    by_ac: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for batch in batches:
        by_ac[batch["autoclave_id"]].append(batch)
    for ac_id, rows in by_ac.items():
        ordered = sorted(rows, key=lambda row: (row["start"], row["end"]))
        for i, batch in enumerate(ordered):
            for maint in data["maintenance"]:
                if maint["autoclave_id"] == ac_id and overlaps(batch["start"], batch["end"], number(maint["start_min"]), number(maint["end_min"])):
                    errors.append(f"{batch['batch_id']}: overlaps maintenance on {ac_id}")
            if i == 0:
                continue
            prev = ordered[i-1]
            if overlaps(prev["start"], prev["end"], batch["start"], batch["end"]):
                errors.append(f"{prev['batch_id']} and {batch['batch_id']}: overlapping use of {ac_id}")
            setup = setup_required(data, prev["recipe_id"], batch["recipe_id"])
            setup_penalty += setup
            if batch["start"] < prev["end"] + setup - EPS:
                errors.append(f"{batch['batch_id']}: insufficient resin cleanup after {prev['batch_id']} on {ac_id}")
    return setup_penalty


def check_interval_capacity(label: str, capacity: int, intervals: list[tuple[float, float, str]], errors: list[str]) -> int:
    points: set[float] = set()
    for start, end, _ in intervals:
        points.add(start); points.add(end)
    max_active = 0
    ordered = sorted(points)
    for a, b in zip(ordered, ordered[1:]):
        if b <= a + EPS:
            continue
        mid = (a + b) / 2.0
        active = [name for start, end, name in intervals if start <= mid + EPS and mid <= end - EPS]
        max_active = max(max_active, len(active))
        if len(active) > capacity:
            errors.append(f"{label}: capacity {capacity} exceeded during {a:.1f}-{b:.1f} by {len(active)} intervals")
    return max_active


def check_calendar_capacity(
    label: str,
    rows: list[dict[str, str]],
    intervals: list[tuple[float, float, str]],
    errors: list[str],
) -> int:
    points: set[float] = set()
    for start, end, _ in intervals:
        points.add(start)
        points.add(end)
    for row in rows:
        points.add(number(row["start_min"]))
        points.add(number(row["end_min"]))
    max_active = 0
    for a, b in zip(sorted(points), sorted(points)[1:]):
        if b <= a + EPS:
            continue
        mid = (a + b) / 2.0
        active = [name for start, end, name in intervals if start <= mid + EPS and mid <= end - EPS]
        if not active:
            continue
        cap = 0
        for row in rows:
            if number(row["start_min"]) <= mid + EPS and mid <= number(row["end_min"]) + EPS:
                cap = integer(row["capacity"])
                break
        max_active = max(max_active, len(active))
        if len(active) > cap:
            errors.append(f"{label}: capacity {cap} exceeded during {a:.1f}-{b:.1f} by {len(active)} intervals")
    return max_active


def check_shared_resources(data: dict[str, Any], batches: list[dict[str, Any]], errors: list[str]) -> dict[str, Any]:
    fixture_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    operator_intervals: dict[str, list[tuple[float, float, str]]] = defaultdict(list)
    cooling_intervals: list[tuple[float, float, str]] = []
    inspection_intervals: list[tuple[float, float, str]] = []
    horizon = number(data["config"]["planning_horizon_min"])
    for batch in batches:
        ac = data["autoclaves"][batch["autoclave_id"]]
        load_end = batch["start"] + loading_duration(data, batch["recipe_id"], len(batch["part_ids"]))
        operator_intervals[ac["operator_skill"]].append((batch["start"], load_end, batch["batch_id"]))
        for part_id in batch["part_ids"]:
            fixture = data["parts"][part_id]["fixture_type"]
            fixture_intervals[fixture].append((batch["start"], batch["end"], f"{batch['batch_id']}:{part_id}"))
        cool_start = batch["end"]
        cool_end = cool_start + cooling_duration(data, batch)
        cooling_intervals.append((cool_start, cool_end, batch["batch_id"]))
        if cool_end > horizon + EPS:
            errors.append(f"{batch['batch_id']}: cooling interval ends outside planning horizon")
        inspect_min = inspection_duration(data, batch)
        if inspect_min > EPS:
            inspect_start = cool_end
            inspect_end = inspect_start + inspect_min
            inspection_intervals.append((inspect_start, inspect_end, batch["batch_id"]))
            if inspect_end > horizon + EPS:
                errors.append(f"{batch['batch_id']}: inspection interval ends outside planning horizon")
    max_fixture = {}
    for fixture, intervals in fixture_intervals.items():
        cap = integer(data["fixtures"][fixture]["capacity"])
        max_fixture[fixture] = check_interval_capacity(f"Fixture {fixture}", cap, intervals, errors)
    max_operator = {}
    for skill, intervals in operator_intervals.items():
        rows = [row for row in data["operators"] if row["skill"] == skill]
        points = set()
        for start, end, _ in intervals:
            points.add(start); points.add(end)
        for row in rows:
            points.add(number(row["start_min"])); points.add(number(row["end_min"]))
        ordered = sorted(points)
        max_seen = 0
        for a, b in zip(ordered, ordered[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = [name for start, end, name in intervals if start <= mid + EPS and mid <= end - EPS]
            if not active:
                continue
            cap = 0
            for row in rows:
                if number(row["start_min"]) <= mid + EPS and mid <= number(row["end_min"]) + EPS:
                    cap = integer(row["capacity"])
                    break
            max_seen = max(max_seen, len(active))
            if len(active) > cap:
                errors.append(f"Operator skill {skill}: capacity {cap} exceeded during {a:.1f}-{b:.1f}")
        max_operator[skill] = max_seen
    max_cooling = check_calendar_capacity("Cooling lane", data["cooling"], cooling_intervals, errors)
    inspection_rows = [row for row in data["inspection"] if row.get("resource") == "ndt_cell"]
    max_inspection = check_calendar_capacity("NDT inspection cell", inspection_rows, inspection_intervals, errors)
    return {
        "max_fixture_use": max_fixture,
        "max_operator_use": max_operator,
        "max_cooling_lane_use": max_cooling,
        "max_ndt_inspection_use": max_inspection,
    }


def energy_cost_and_caps(data: dict[str, Any], batches: list[dict[str, Any]], errors: list[str]) -> tuple[float, dict[str, int]]:
    cost = 0.0
    max_active_by_label = {}
    for row in data["energy"]:
        s = number(row["start_min"]); e = number(row["end_min"])
        cap = integer(row["max_active_autoclaves"])
        points = {s, e}
        for batch in batches:
            if overlaps(batch["start"], batch["end"], s, e):
                points.add(max(s, batch["start"])); points.add(min(e, batch["end"]))
        max_active = 0
        for a, b in zip(sorted(points), sorted(points)[1:]):
            if b <= a + EPS:
                continue
            mid = (a + b) / 2.0
            active = [batch for batch in batches if batch["start"] <= mid + EPS and mid <= batch["end"] - EPS]
            max_active = max(max_active, len(active))
            if len(active) > cap:
                errors.append(f"Energy window {row['label']}: active autoclaves {len(active)} exceed cap {cap} during {a:.1f}-{b:.1f}")
            for batch in active:
                ac = data["autoclaves"][batch["autoclave_id"]]
                recipe = data["recipes"][batch["recipe_id"]]
                cost += ((b - a) / 60.0) * number(ac["energy_kw"]) * number(recipe["energy_multiplier"]) * number(row["tariff_per_kwh"])
        max_active_by_label[row["label"]] = max(max_active_by_label.get(row["label"], 0), max_active)
    return cost, max_active_by_label


def program_commitments(data: dict[str, Any], batches: list[dict[str, Any]], errors: list[str]) -> dict[str, Any]:
    completion_by_part = {}
    for batch in batches:
        for pid in batch["part_ids"]:
            completion_by_part[pid] = batch["end"]
    diagnostics = {}
    by_program: dict[str, list[str]] = defaultdict(list)
    for pid, part in data["parts"].items():
        by_program[part["program_id"]].append(pid)
    for row in data["programs"]:
        program = row["program_id"]
        parts = by_program.get(program, [])
        if not parts:
            continue
        due = number(row["commitment_due_min"])
        completed = sum(1 for pid in parts if completion_by_part.get(pid, math.inf) <= due + EPS)
        fraction = completed / len(parts)
        required = number(row["min_on_time_fraction"])
        diagnostics[program] = {"completed_by_commitment": completed, "total": len(parts), "fraction": fraction, "required": required}
        if fraction + EPS < required:
            errors.append(f"Program {program}: on-time fraction {fraction:.3f} below required {required:.3f}")
    return diagnostics


def objective_terms(data: dict[str, Any], batches: list[dict[str, Any]], setup_minutes_total: float, energy_cost: float) -> dict[str, float]:
    cfg = data["config"]
    completion_by_part = {}
    start_by_part = {}
    for batch in batches:
        for pid in batch["part_ids"]:
            completion_by_part[pid] = batch["end"]
            start_by_part[pid] = batch["start"]
    tardiness_cost = 0.0
    out_risk = 0.0
    for pid, part in data["parts"].items():
        completion = completion_by_part.get(pid, math.inf)
        start = start_by_part.get(pid, math.inf)
        if not math.isfinite(completion) or not math.isfinite(start):
            tardiness_cost += 1_000_000.0
            out_risk += 1_000_000.0
            continue
        tardiness_cost += max(0.0, completion - number(part["due_min"])) * number(part["priority_weight"]) * number(cfg["tardiness_penalty_scale"])
        threshold = number(part["release_min"]) + number(cfg["out_time_risk_threshold_fraction"]) * number(part["max_out_time_min"])
        out_risk += max(0.0, start - threshold) * number(cfg["out_time_risk_penalty_per_min"]) * number(part["non_round_quality_index"])
    setup_cost = setup_minutes_total * number(cfg["setup_penalty_per_min"])
    batch_cost = 37.5 * len(batches)
    inspection_cost = sum(inspection_duration(data, batch) for batch in batches) * number(cfg.get("inspection_congestion_penalty_per_min", 0.0), 0.0)
    return {
        "weighted_tardiness_cost": tardiness_cost,
        "energy_cost": energy_cost,
        "setup_cost": setup_cost,
        "out_time_risk_cost": out_risk,
        "inspection_congestion_cost": inspection_cost,
        "batch_count_cost": batch_cost,
        "total_cost": tardiness_cost + energy_cost + setup_cost + out_risk + inspection_cost + batch_cost,
    }


def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_data(env_dir)
    batches, errors = parse_solution(solution_path, data)
    check_batch_content(data, batches, errors)
    setup_minutes_total = check_autoclave_timeline(data, batches, errors)
    resource_diag = check_shared_resources(data, batches, errors)
    energy_cost, energy_diag = energy_cost_and_caps(data, batches, errors)
    program_diag = program_commitments(data, batches, errors)
    terms = objective_terms(data, batches, setup_minutes_total, energy_cost) if batches else {"total_cost": math.inf}
    feasible = len(errors) == 0
    return {
        "feasible": feasible,
        "errors": errors[:50],
        "error_count": len(errors),
        "objective": terms["total_cost"] if math.isfinite(terms["total_cost"]) else None,
        "total_cost": terms["total_cost"] if math.isfinite(terms["total_cost"]) else None,
        "batch_count": len(batches),
        "scheduled_parts": sum(len(batch["part_ids"]) for batch in batches),
        "setup_minutes": setup_minutes_total,
        "cost_terms": terms,
        "resource_diagnostics": resource_diag,
        "energy_diagnostics": energy_diag,
        "program_commitments": program_diag,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

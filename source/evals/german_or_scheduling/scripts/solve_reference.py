#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    build_intervals,
    f,
    i,
    load_data,
    overlap,
    required_equipment,
    to_bool,
    validate_and_score,
)


def option_is_locally_valid(case_id: str, row: dict[str, str], item: dict[str, Any], data: dict[str, Any]) -> bool:
    config = data["config"]
    days = data["days"]
    day_pos = data["day_pos"]
    rooms = data["rooms"]
    room_calendar = data["room_calendar"]
    team_availability = data["team_availability"]
    protected_windows = data["protected_windows"]
    pacu_capacity = data["pacu_capacity"]

    case = data["cases"][case_id]
    day = row["day"]
    room_id = row["room_id"]
    start = float(row["planned_start_minute"])
    profile = item["profile"]
    room = rooms[room_id]
    cal = room_calendar.get((day, room_id))
    if cal is None:
        return False
    if day_pos[day] < day_pos[case["earliest_day"]] or day_pos[day] > day_pos[case["latest_day"]]:
        return False
    if to_bool(case["same_day_admit"]) and start < 540:
        return False
    if (
        float(profile["total_or"]) >= float(config["long_case_threshold_minutes"])
        and not to_bool(case["late_long_case_ok"])
        and start > float(config["long_case_latest_start_minute"])
    ):
        return False
    if case["patient_type"] == "outpatient" and item["pacu"][1] > f(days[day], "outpatient_desk_close_minute"):
        return False
    for t in range(int(item["pacu"][0] // 15 * 15), int(item["pacu"][1] // 15 * 15 + 15), 15):
        if not any(
            cap["day"] == day and f(cap, "start_minute") <= t < f(cap, "end_minute")
            for cap in pacu_capacity
        ):
            return False
    if start < f(cal, "open_start_minute"):
        return False
    if item["room"][1] > f(cal, "latest_exit_minute"):
        return False
    if profile["procedure_group"] not in set(room["service_groups"].split(";")):
        return False
    if int(profile["requires_lap_tower"]) and not to_bool(room["has_lap_tower"]):
        return False
    if int(profile["requires_flex_scope"]) and not to_bool(room["has_flex_scope"]):
        return False
    if int(profile["requires_ultrasound"]) and not to_bool(room["has_ultrasound"]):
        return False
    if int(profile["requires_isolation_capable_room"]) and not to_bool(room["isolation_capable"]):
        return False
    avail = team_availability.get((case["surgical_team_id"], day))
    if avail is None:
        return False
    if item["team"][0] < f(avail, "available_start_minute"):
        return False
    if item["team"][1] > f(avail, "available_end_minute"):
        return False
    for win in protected_windows:
        if win["day"] == day and win["room_id"] == room_id:
            if overlap(item["room"][0], item["room"][1], f(win, "start_minute"), f(win, "end_minute")):
                if i(case, "priority_level") > i(win, "protected_for_priority_at_most"):
                    return False
    return True


def option_cost(case_id: str, item: dict[str, Any], data: dict[str, Any]) -> float:
    case = data["cases"][case_id]
    cal = data["room_calendar"][(item["day"], item["room_id"])]
    day_pos = data["day_pos"]
    priority = i(case, "priority_level")
    delta = day_pos[item["day"]] - day_pos[case["target_day"]]
    cost = 0.0
    if delta > 0:
        cost += delta * (900.0 / priority)
    elif delta < 0:
        cost += abs(delta) * 35.0
    if case.get("preferred_room_id") and case["preferred_room_id"] != item["room_id"]:
        cost += 80.0
    regular_end = f(cal, "regular_end_minute")
    cost += max(0.0, item["room"][1] - regular_end) * 12.0
    cost += max(0.0, item["robust_room_end"] - regular_end) * 3.0
    if item["profile"]["contamination_level"] in {"contaminated", "isolation"}:
        cost += max(0.0, 960.0 - item["start"]) * 0.8
    return cost


def build_options(data: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, list[str]]]:
    config = data["config"]
    cases = data["cases"]
    days = data["day_order"]
    rooms = data["rooms"]
    room_calendar = data["room_calendar"]
    grid = int(config["start_grid_minutes"])
    options: list[dict[str, Any]] = []
    by_case: dict[str, list[str]] = defaultdict(list)

    for case_id, case in cases.items():
        for day in days:
            for room_id in rooms:
                cal = room_calendar.get((day, room_id))
                if cal is None:
                    continue
                start = i(cal, "open_start_minute")
                while start <= i(cal, "latest_exit_minute"):
                    row = {
                        "case_id": case_id,
                        "status": "scheduled",
                        "day": day,
                        "room_id": room_id,
                        "planned_start_minute": str(start),
                    }
                    item = build_intervals(case_id, case, row, data)
                    if option_is_locally_valid(case_id, row, item, data):
                        option_id = f"O{len(options):06d}"
                        item["option_id"] = option_id
                        item["cost"] = option_cost(case_id, item, data)
                        options.append(item)
                        by_case[case_id].append(option_id)
                    start += grid
    return options, dict(by_case)


def active_in_slot(interval: tuple[float, float], slot_start: float, slot_end: float) -> bool:
    return overlap(interval[0], interval[1], slot_start, slot_end)


def add_slot_capacity(
    model: gp.Model,
    x: gp.tupledict,
    options: list[dict[str, Any]],
    option_ids: list[str],
    key_name: str,
    groups: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]],
    capacity_lookup: dict[tuple[str, str, int], int] | dict[tuple[str, str], int],
    slot_minutes: int = 15,
) -> None:
    del options, option_ids
    for key, intervals in groups.items():
        if not intervals:
            continue
        lo = int(min(s for _oid, (s, _e) in intervals) // slot_minutes * slot_minutes)
        hi = int(max(e for _oid, (_s, e) in intervals) // slot_minutes * slot_minutes + slot_minutes)
        for t in range(lo, hi, slot_minutes):
            active = [oid for oid, interval in intervals if active_in_slot(interval, t, t + slot_minutes)]
            if not active:
                continue
            cap = capacity_lookup.get((key[0], key[1], t), capacity_lookup.get(key, 1))  # type: ignore[arg-type]
            if cap is None:
                cap = 1
            model.addConstr(gp.quicksum(x[oid] for oid in active) <= int(cap), name=f"{key_name}[{key},{t}]")


def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    output: Path | None = None,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    cases = data["cases"]
    team_availability = data["team_availability"]
    equipment = data["equipment"]
    pacu_capacity = data["pacu_capacity"]
    options, by_case = build_options(data)
    option_ids = [item["option_id"] for item in options]
    opt = {item["option_id"]: item for item in options}

    model = gp.Model("german_or_weekly_scheduling_reference")
    if quiet:
        model.Params.OutputFlag = 0
    if time_limit is not None:
        model.Params.TimeLimit = time_limit
    model.Params.SCIPGap = mip_gap

    x = model.addVars(option_ids, vtype=SCIP.BINARY, name="schedule_option")
    postpone_ids = [case_id for case_id, row in cases.items() if not to_bool(row["must_schedule"])]
    postpone = model.addVars(postpone_ids, vtype=SCIP.BINARY, name="postpone")

    for case_id in cases:
        terms = gp.quicksum(x[oid] for oid in by_case.get(case_id, []))
        if case_id in postpone:
            model.addConstr(terms + postpone[case_id] == 1, name=f"decide[{case_id}]")
        else:
            model.addConstr(terms == 1, name=f"schedule_committed[{case_id}]")

    groups_room: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    groups_team: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    groups_pod: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    groups_equipment: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    groups_pacu: dict[tuple[str, str], list[tuple[str, tuple[float, float]]]] = defaultdict(list)
    options_by_team_day: dict[tuple[str, str], list[str]] = defaultdict(list)
    options_by_group: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))

    team_gap = float(config["team_handoff_gap_minutes"])
    an_gap = float(config["anesthesia_handoff_gap_minutes"])
    for item in options:
        oid = item["option_id"]
        case = item["case"]
        room = data["rooms"][item["room_id"]]
        groups_room[(item["day"], item["room_id"])].append((oid, item["room"]))
        groups_team[(item["day"], case["surgical_team_id"])].append(
            (oid, (item["team"][0], item["team"][1] + team_gap))
        )
        groups_pod[(item["day"], room["anesthesia_pod_id"])].append(
            (oid, (item["induction"][0], item["induction"][1] + an_gap))
        )
        groups_pod[(item["day"], room["anesthesia_pod_id"])].append(
            (oid, (item["emergence"][0], item["emergence"][1] + an_gap))
        )
        for eq in required_equipment(item["profile"]):
            groups_equipment[(item["day"], eq)].append((oid, item["main_equipment"]))
        groups_pacu[(item["day"], "PACU")].append((oid, item["pacu"]))
        options_by_team_day[(case["surgical_team_id"], item["day"])].append(oid)
        if case["paired_case_group"]:
            options_by_group[case["paired_case_group"]][case["case_id"]].append(oid)

    add_slot_capacity(model, x, options, option_ids, "room", groups_room, defaultdict(lambda: 1))
    add_slot_capacity(model, x, options, option_ids, "team", groups_team, defaultdict(lambda: 1))
    add_slot_capacity(model, x, options, option_ids, "anesthesia_pod", groups_pod, defaultdict(lambda: 1))
    equipment_caps = {(day_eq[0], day_eq[1]): i(equipment[day_eq[1]], "quantity") for day_eq in groups_equipment}
    add_slot_capacity(model, x, options, option_ids, "equipment", groups_equipment, equipment_caps)

    pacu_caps: dict[tuple[str, str, int], int] = {}
    for row in pacu_capacity:
        for t in range(i(row, "start_minute"), i(row, "end_minute"), 15):
            pacu_caps[(row["day"], "PACU", t)] = i(row, "beds_available")
    add_slot_capacity(model, x, options, option_ids, "pacu", groups_pacu, pacu_caps)

    for (team_id, day), oid_list in options_by_team_day.items():
        model.addConstr(
            gp.quicksum(x[oid] for oid in oid_list) <= i(team_availability[(team_id, day)], "max_cases"),
            name=f"team_daily_case_limit[{team_id},{day}]",
        )

    # Once a contaminated/isolation case has begun in a room, later clean cases
    # are not allowed in that room-day program.
    options_by_room_day: dict[tuple[str, str], list[str]] = defaultdict(list)
    for item in options:
        options_by_room_day[(item["day"], item["room_id"])].append(item["option_id"])
    for (day, room_id), oid_list in options_by_room_day.items():
        contaminating = [
            oid for oid in oid_list
            if opt[oid]["profile"]["contamination_level"] in {"contaminated", "isolation"}
        ]
        clean = [oid for oid in oid_list if opt[oid]["profile"]["contamination_level"] == "clean"]
        for clean_oid in clean:
            earlier_dirty = [
                oid for oid in contaminating
                if opt[oid]["start"] < opt[clean_oid]["start"] - 1e-8
            ]
            if earlier_dirty:
                model.addConstr(
                    x[clean_oid] + gp.quicksum(x[oid] for oid in earlier_dirty) <= 1,
                    name=f"clean_after_dirty[{day},{room_id},{clean_oid}]",
                )

    # Same-patient paired groups are modeled through compatible option pairs.
    max_pair_gap = float(config["paired_case_max_gap_minutes"])
    for group, members in options_by_group.items():
        case_ids = sorted(members)
        if len(case_ids) != 2:
            continue
        a, b = case_ids
        compatible_pairs: list[tuple[str, str]] = []
        for oa in members[a]:
            ia = opt[oa]
            for ob in members[b]:
                ib = opt[ob]
                if ia["day"] != ib["day"] or ia["room_id"] != ib["room_id"]:
                    continue
                if ia["start"] <= ib["start"]:
                    first, second = ia, ib
                else:
                    first, second = ib, ia
                if second["start"] + 1e-8 < first["room"][1]:
                    continue
                if second["start"] - first["room"][1] > max_pair_gap + 1e-8:
                    continue
                compatible_pairs.append((oa, ob))
        w = model.addVars(range(len(compatible_pairs)), vtype=SCIP.BINARY, name=f"pair_{group}")
        model.addConstr(gp.quicksum(w[k] for k in range(len(compatible_pairs))) == 1, name=f"pair_select[{group}]")
        for oid in members[a]:
            model.addConstr(
                x[oid] == gp.quicksum(w[k] for k, pair in enumerate(compatible_pairs) if pair[0] == oid),
                name=f"pair_link_a[{group},{oid}]",
            )
        for oid in members[b]:
            model.addConstr(
                x[oid] == gp.quicksum(w[k] for k, pair in enumerate(compatible_pairs) if pair[1] == oid),
                name=f"pair_link_b[{group},{oid}]",
            )
        for k, (oa, ob) in enumerate(compatible_pairs):
            ia, ib = opt[oa], opt[ob]
            first, second = (ia, ib) if ia["start"] <= ib["start"] else (ib, ia)
            for other in groups_room[(first["day"], first["room_id"])]:
                other_id = other[0]
                if other_id in {oa, ob}:
                    continue
                other_item = opt[other_id]
                if first["start"] < other_item["start"] < second["start"]:
                    model.addConstr(w[k] + x[other_id] <= 1, name=f"pair_no_interrupt[{group},{k},{other_id}]")

    objective = gp.quicksum(item["cost"] * x[item["option_id"]] for item in options)
    objective += gp.quicksum((7500.0 / i(cases[cid], "priority_level")) * postpone[cid] for cid in postpone_ids)
    model.setObjective(objective, SCIP.MINIMIZE)
    model.optimize()

    if model.SolCount == 0:
        raise RuntimeError(f"No feasible incumbent found by reference solver. status={model.Status}")

    selected = [oid for oid in option_ids if x[oid].X > 0.5]
    postponed = [cid for cid in postpone_ids if postpone[cid].X > 0.5]
    rows: list[dict[str, str]] = []
    selected_by_case = {opt[oid]["case_id"]: opt[oid] for oid in selected}
    for case_id in sorted(cases):
        item = selected_by_case.get(case_id)
        if item is None:
            rows.append(
                {
                    "case_id": case_id,
                    "status": "postponed",
                    "day": "",
                    "room_id": "",
                    "planned_start_minute": "",
                }
            )
        else:
            rows.append(
                {
                    "case_id": case_id,
                    "status": "scheduled",
                    "day": item["day"],
                    "room_id": item["room_id"],
                    "planned_start_minute": str(int(round(item["start"]))),
                }
            )

    if output is None:
        output = env_dir / "submissions" / "solution.csv"
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["case_id", "status", "day", "room_id", "planned_start_minute"])
        writer.writeheader()
        writer.writerows(rows)

    evaluation = validate_and_score(output, env_dir)
    result = {
        "status": model.Status,
        "objective": model.ObjVal if model.SolCount else None,
        "bound": model.ObjBound if model.SolCount else None,
        "mip_gap": model.SCIPGap if model.SolCount else None,
        "selected_options": len(selected),
        "postponed_cases": len(postponed),
        "solution_path": str(output),
        "evaluation": evaluation,
        "model_size": {
            "variables": model.NumVars,
            "binary_variables": sum(1 for var in model.getVars() if var.VType == SCIP.BINARY),
            "constraints": model.NumConstrs,
        },
    }
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    raise SystemExit(0 if result["evaluation"]["feasible"] else 1)


if __name__ == "__main__":
    main()

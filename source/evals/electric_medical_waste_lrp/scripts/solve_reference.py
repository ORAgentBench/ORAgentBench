#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import itertools
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    evaluate,
    load_data,
)


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def node_xy(data: dict[str, Any], node_id: str) -> tuple[float, float]:
    row = data["nodes"][node_id]
    return float(row["x_km"]), float(row["y_km"])


def euclid(data: dict[str, Any], a: str, b: str) -> float:
    ax, ay = node_xy(data, a)
    bx, by = node_xy(data, b)
    return math.hypot(ax - bx, ay - by)


def accepts(data: dict[str, Any], facility_id: str, clinic: dict[str, str]) -> bool:
    if f(clinic, "red_kg") > 1e-6 and int(data["rules"][(facility_id, "red")]["accepted"]) != 1:
        return False
    if f(clinic, "yellow_kg") > 1e-6 and int(data["rules"][(facility_id, "yellow")]["accepted"]) != 1:
        return False
    return True


def arc_distance(data: dict[str, Any], a: str, b: str) -> float:
    arc = data["arcs"].get((a, b))
    if arc is not None:
        return f(arc, "distance_km")
    return euclid(data, a, b)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> Model:
    """Facility-opening and clinic-to-treatment assignment relaxation.

    The downstream route constructor still handles EV timing, charging, permits,
    incompatibilities, and sequence-level feasibility. This model captures the
    location-routing master decision: which facilities to open and where each
    clinic's red/yellow waste should be treated.
    """
    data = load_data(env_dir)
    model = Model("electric_medical_waste_location_assignment")
    model.hideOutput()

    clinics = list(sorted(data["clinics"]))
    facilities = list(sorted(data["facilities"]))
    open_var = {fid: model.addVar(vtype="B", name=f"open[{fid}]") for fid in facilities}
    assign: dict[tuple[str, str], Any] = {}
    for cid in clinics:
        clinic = data["clinics"][cid]
        for fid in facilities:
            if accepts(data, fid, clinic):
                assign[(cid, fid)] = model.addVar(vtype="B", name=f"assign[{cid},{fid}]")

    for cid in clinics:
        choices = [assign[(cid, fid)] for fid in facilities if (cid, fid) in assign]
        if not choices:
            raise ValueError(f"No compatible treatment facility for clinic {cid}")
        model.addCons(quicksum(choices) == 1.0, name=f"assign_once[{cid}]")

    max_open = int(data["config"]["max_open_facilities"])
    model.addCons(quicksum(open_var[fid] for fid in facilities) <= max_open, name="max_open_facilities")
    min_throughput = float(data["config"].get("minimum_facility_throughput_kg", 0.0))
    for fid in facilities:
        assigned_terms = [assign[(cid, fid)] for cid in clinics if (cid, fid) in assign]
        if not assigned_terms:
            model.addCons(open_var[fid] == 0.0, name=f"unused_facility_closed[{fid}]")
            continue
        for var in assigned_terms:
            model.addCons(var <= open_var[fid], name=f"assign_requires_open[{fid},{var.name}]")
        total_expr = quicksum(
            (f(data["clinics"][cid], "red_kg") + f(data["clinics"][cid], "yellow_kg")) * assign[(cid, fid)]
            for cid in clinics
            if (cid, fid) in assign
        )
        red_expr = quicksum(
            f(data["clinics"][cid], "red_kg") * assign[(cid, fid)]
            for cid in clinics
            if (cid, fid) in assign
        )
        yellow_expr = quicksum(
            f(data["clinics"][cid], "yellow_kg") * assign[(cid, fid)]
            for cid in clinics
            if (cid, fid) in assign
        )
        model.addCons(total_expr <= f(data["facilities"][fid], "daily_capacity_kg") * open_var[fid], name=f"facility_total_cap[{fid}]")
        model.addCons(red_expr <= f(data["facilities"][fid], "red_capacity_kg") * open_var[fid], name=f"facility_red_cap[{fid}]")
        model.addCons(yellow_expr <= f(data["facilities"][fid], "yellow_capacity_kg") * open_var[fid], name=f"facility_yellow_cap[{fid}]")
        model.addCons(
            total_expr <= sum(f(row, "max_kg") for row in data["facility_windows"].get(fid, [])) * open_var[fid],
            name=f"facility_window_kg_cap[{fid}]",
        )
        if min_throughput > 0:
            model.addCons(total_expr >= min_throughput * open_var[fid], name=f"facility_min_throughput[{fid}]")

    distance_cost = float(data["config"].get("distance_cost_per_km", data["config"].get("travel_cost_per_km", 1.0)))
    objective_terms = []
    for fid in facilities:
        objective_terms.append(f(data["facilities"][fid], "open_cost") * open_var[fid])
    for (cid, fid), var in assign.items():
        clinic = data["clinics"][cid]
        facility = data["facilities"][fid]
        red = f(clinic, "red_kg")
        yellow = f(clinic, "yellow_kg")
        treatment = 0.0
        if red > 0:
            treatment += red * f(data["rules"][(fid, "red")], "treatment_cost_per_kg")
        if yellow > 0:
            treatment += yellow * f(data["rules"][(fid, "yellow")], "treatment_cost_per_kg")
        travel_proxy = (
            arc_distance(data, "D0", clinic["node_id"])
            + arc_distance(data, clinic["node_id"], facility["node_id"])
            + 0.35 * arc_distance(data, facility["node_id"], "D0")
        )
        urgency = max(0.0, 720.0 - f(clinic, "latest_min")) * 0.01
        objective_terms.append((treatment + distance_cost * travel_proxy + urgency * (red + yellow)) * var)
    model.setObjective(quicksum(objective_terms), "minimize")
    return model


def solve_assignment_model(data: dict[str, Any], env_dir: Path) -> dict[str, str] | None:
    model = build_model(env_dir)
    model.setParam("limits/time", 30.0)
    model.setParam("limits/gap", 0.01)
    model.optimize()
    if model.getNSols() == 0:
        return None
    assignment: dict[str, str] = {}
    for var in model.getVars():
        if not var.name.startswith("assign[") or model.getVal(var) < 0.5:
            continue
        body = var.name[len("assign[") : -1]
        clinic_id, facility_id = body.split(",", 1)
        assignment[clinic_id] = facility_id
    if set(assignment) != set(data["clinics"]):
        return None
    return assignment


def route_distance(data: dict[str, Any], nodes: list[str]) -> float:
    total = 0.0
    for a, b in zip(nodes, nodes[1:]):
        total += f(data["arcs"][(a, b)], "distance_km")
    return total


def nearest_charger(data: dict[str, Any], node_id: str) -> str:
    return min(
        data["chargers"],
        key=lambda cid: (euclid(data, node_id, data["chargers"][cid]["node_id"]), cid),
    )


def clinics_compatible(data: dict[str, Any], group: list[dict[str, str]], clinic: dict[str, str]) -> bool:
    for existing in group:
        if frozenset((existing["clinic_id"], clinic["clinic_id"])) in data["incompatible_pairs"]:
            return False
    return True


def vehicle_can_take_chunk(
    data: dict[str, Any],
    vehicle_id: str,
    chunk: dict[str, Any],
    used_isolation: int,
) -> bool:
    permit = data["vehicle_permits"][vehicle_id]
    isolation_count = 0
    for clinic_id in chunk["clinics"]:
        priority = data["clinics"][clinic_id]["priority_class"]
        if int(permit.get(f"allow_{priority}", "0")) != 1:
            return False
        if priority == "isolation":
            isolation_count += 1
    return used_isolation + isolation_count <= int(permit["max_isolation_pickups"])


def chunk_isolation_count(data: dict[str, Any], chunk: dict[str, Any]) -> int:
    return sum(1 for clinic_id in chunk["clinics"] if data["clinics"][clinic_id]["priority_class"] == "isolation")


def assign_facilities(
    data: dict[str, Any],
    facility_ids: tuple[str, ...],
    order_key: str,
) -> dict[str, str] | None:
    remaining = {
        fid: {
            "total": f(data["facilities"][fid], "daily_capacity_kg"),
            "red": f(data["facilities"][fid], "red_capacity_kg"),
            "yellow": f(data["facilities"][fid], "yellow_capacity_kg"),
        }
        for fid in facility_ids
    }
    clinics = list(data["clinics"].values())
    if order_key == "latest":
        clinics.sort(key=lambda row: (f(row, "latest_min"), -f(row, "red_kg") - f(row, "yellow_kg"), row["clinic_id"]))
    elif order_key == "demand":
        clinics.sort(key=lambda row: (-(f(row, "red_kg") + f(row, "yellow_kg")), f(row, "latest_min"), row["clinic_id"]))
    else:
        clinics.sort(key=lambda row: (row["zone"], f(row, "latest_min"), row["clinic_id"]))

    assignment: dict[str, str] = {}
    for clinic in clinics:
        red = f(clinic, "red_kg")
        yellow = f(clinic, "yellow_kg")
        total = red + yellow
        candidates = []
        for fid in facility_ids:
            if not accepts(data, fid, clinic):
                continue
            cap = remaining[fid]
            if cap["total"] + 1e-6 < total or cap["red"] + 1e-6 < red or cap["yellow"] + 1e-6 < yellow:
                continue
            facility_node = data["facilities"][fid]["node_id"]
            clinic_node = clinic["node_id"]
            slack = min(cap["total"] - total, cap["red"] - red if red > 0 else cap["total"], cap["yellow"] - yellow if yellow > 0 else cap["total"])
            candidates.append((euclid(data, clinic_node, facility_node) - 0.001 * slack, fid))
        if not candidates:
            return None
        _, chosen = min(candidates)
        assignment[clinic["clinic_id"]] = chosen
        remaining[chosen]["total"] -= total
        remaining[chosen]["red"] -= red
        remaining[chosen]["yellow"] -= yellow
    return assignment


def chunk_facility(
    data: dict[str, Any],
    clinic_ids: list[str],
    facility_id: str,
    chunk_size: int,
    order_key: str,
) -> list[dict[str, Any]]:
    clinics = [data["clinics"][cid] for cid in clinic_ids]
    if order_key == "zone":
        clinics.sort(key=lambda row: (math.atan2(node_xy(data, row["node_id"])[1], node_xy(data, row["node_id"])[0]), f(row, "latest_min"), row["clinic_id"]))
    elif order_key == "demand":
        clinics.sort(key=lambda row: (-(f(row, "red_kg") + f(row, "yellow_kg")), f(row, "latest_min"), row["clinic_id"]))
    else:
        clinics.sort(key=lambda row: (f(row, "latest_min"), f(row, "earliest_min"), row["clinic_id"]))

    vehicle_cap = min(f(row, "capacity_kg") for row in data["vehicles"].values()) * 0.94
    red_cap = min(f(row, "red_compartment_kg") for row in data["vehicles"].values()) * 0.92
    yellow_cap = min(f(row, "yellow_compartment_kg") for row in data["vehicles"].values()) * 0.92
    chunks: list[dict[str, Any]] = []
    pending = clinics[:]
    while pending:
        group: list[dict[str, str]] = []
        red = yellow = total = 0.0
        isolation = 0
        kept: list[dict[str, str]] = []
        for clinic in pending:
            c_red = f(clinic, "red_kg")
            c_yellow = f(clinic, "yellow_kg")
            c_total = c_red + c_yellow
            c_isolation = 1 if clinic["priority_class"] == "isolation" else 0
            if (
                len(group) < chunk_size
                and total + c_total <= vehicle_cap
                and red + c_red <= red_cap
                and yellow + c_yellow <= yellow_cap
                and isolation + c_isolation <= 2
                and clinics_compatible(data, group, clinic)
            ):
                group.append(clinic)
                red += c_red
                yellow += c_yellow
                total += c_total
                isolation += c_isolation
            else:
                kept.append(clinic)
        if not group:
            group = [pending[0]]
            kept = pending[1:]
        facility_node = data["facilities"][facility_id]["node_id"]
        route_nodes = [clinic["node_id"] for clinic in group] + [facility_node]
        chunks.append(
            {
                "facility_id": facility_id,
                "clinics": [clinic["clinic_id"] for clinic in group],
                "load": total,
                "distance_hint": route_distance(data, ["D0"] + route_nodes + ["D0"]),
            }
        )
        pending = kept
    return chunks


def build_rows(data: dict[str, Any], chunks: list[dict[str, Any]], strategy: str) -> list[dict[str, str]]:
    vehicles = list(sorted(data["vehicles"]))
    vehicle_chunks: dict[str, list[dict[str, Any]]] = {vid: [] for vid in vehicles}
    isolation_used = {vid: 0 for vid in vehicles}
    if strategy == "balance":
        loads = {vid: 0.0 for vid in vehicles}
        for chunk in sorted(chunks, key=lambda item: (-item["distance_hint"], item["facility_id"])):
            feasible = [
                vid
                for vid in vehicles
                if vehicle_can_take_chunk(data, vid, chunk, isolation_used[vid])
            ]
            if not feasible:
                return []
            vid = min(feasible, key=lambda item: (loads[item], len(vehicle_chunks[item]), item))
            vehicle_chunks[vid].append(chunk)
            loads[vid] += chunk["distance_hint"]
            isolation_used[vid] += chunk_isolation_count(data, chunk)
    else:
        for idx, chunk in enumerate(sorted(chunks, key=lambda item: (item["facility_id"], -item["load"]))):
            ordered = vehicles[idx % len(vehicles) :] + vehicles[: idx % len(vehicles)]
            feasible = [
                vid
                for vid in ordered
                if vehicle_can_take_chunk(data, vid, chunk, isolation_used[vid])
            ]
            if not feasible:
                return []
            vid = min(feasible, key=lambda item: (len(vehicle_chunks[item]), item))
            vehicle_chunks[vid].append(chunk)
            isolation_used[vid] += chunk_isolation_count(data, chunk)

    rows: list[dict[str, str]] = []
    for vid in vehicles:
        assigned = vehicle_chunks[vid]
        if not assigned:
            continue
        seq = 1
        rows.append(row("start", vid, seq, data["vehicles"][vid]["start_node"]))
        seq += 1
        for trip_idx, chunk in enumerate(assigned):
            clinics = chunk["clinics"]
            if strategy == "spatial":
                clinics = sorted(
                    clinics,
                    key=lambda cid: (
                        math.atan2(node_xy(data, data["clinics"][cid]["node_id"])[1], node_xy(data, data["clinics"][cid]["node_id"])[0]),
                        data["clinics"][cid]["clinic_id"],
                    ),
                )
            else:
                clinics = sorted(clinics, key=lambda cid: (f(data["clinics"][cid], "latest_min"), data["clinics"][cid]["clinic_id"]))
            for cid in clinics:
                rows.append(row("pickup", vid, seq, data["clinics"][cid]["node_id"], clinic_id=cid))
                seq += 1
            fid = chunk["facility_id"]
            rows.append(row("unload", vid, seq, data["facilities"][fid]["node_id"], facility_id=fid))
            seq += 1
            if trip_idx + 1 < len(assigned):
                charger_id = nearest_charger(data, data["facilities"][fid]["node_id"])
                rows.append(row("charge", vid, seq, data["chargers"][charger_id]["node_id"], charger_id=charger_id, charge_kwh="46.0"))
                seq += 1
        rows.append(row("end", vid, seq, data["vehicles"][vid]["end_node"]))
    return rows


def row(
    row_type: str,
    vehicle_id: str,
    sequence: int,
    node_id: str,
    clinic_id: str = "",
    facility_id: str = "",
    charger_id: str = "",
    charge_kwh: str = "",
) -> dict[str, str]:
    return {
        "row_type": row_type,
        "vehicle_id": vehicle_id,
        "sequence": str(sequence),
        "node_id": node_id,
        "clinic_id": clinic_id,
        "facility_id": facility_id,
        "charger_id": charger_id,
        "charge_kwh": charge_kwh,
    }


def write_solution(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["row_type", "vehicle_id", "sequence", "node_id", "clinic_id", "facility_id", "charger_id", "charge_kwh"]
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def solve(env_dir: Path, output: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    usable_facilities = tuple(
        sorted(
            fid
            for fid in data["facilities"]
            if int(data["rules"][(fid, "red")]["accepted"]) == 1
            and int(data["rules"][(fid, "yellow")]["accepted"]) == 1
        )
    )
    max_open = int(data["config"]["max_open_facilities"])
    best: tuple[float, list[dict[str, str]], dict[str, Any]] | None = None
    candidate_count = 0
    feasible_count = 0
    skipped = 0
    subsets = []
    for size in range(3, min(max_open, len(usable_facilities)) + 1):
        subsets.extend(itertools.combinations(usable_facilities, size))
    if usable_facilities not in subsets:
        subsets.append(usable_facilities)

    model_assignment = solve_assignment_model(data, env_dir)
    assignment_candidates: list[tuple[str, dict[str, str]]] = []
    if model_assignment is not None:
        assignment_candidates.append(("model", model_assignment))
    for subset in subsets:
        for assign_order in ("latest", "demand", "zone"):
            assignment = assign_facilities(data, subset, assign_order)
            if assignment is None:
                skipped += 1
                continue
            assignment_candidates.append((assign_order, assignment))

    seen_assignments: set[tuple[tuple[str, str], ...]] = set()
    for assign_order, assignment in assignment_candidates:
        signature = tuple(sorted(assignment.items()))
        if signature in seen_assignments:
            continue
        seen_assignments.add(signature)
        by_facility: dict[str, list[str]] = defaultdict(list)
        for clinic_id, facility_id in assignment.items():
            by_facility[facility_id].append(clinic_id)
        chunk_order = assign_order if assign_order in {"latest", "demand", "zone"} else "latest"
        for chunk_size in (3, 4, 5):
            chunks: list[dict[str, Any]] = []
            for fid, clinic_ids in by_facility.items():
                chunks.extend(chunk_facility(data, clinic_ids, fid, chunk_size, chunk_order))
            for strategy in ("balance", "round_robin", "spatial"):
                candidate_count += 1
                rows = build_rows(data, chunks, strategy)
                if not rows:
                    skipped += 1
                    continue
                trial = output.with_name(f"{output.stem}_candidate_{candidate_count:03d}{output.suffix}")
                write_solution(trial, rows)
                evaluation = evaluate(trial, env_dir)
                if not evaluation.get("feasible"):
                    continue
                feasible_count += 1
                objective = float(evaluation["objective"])
                if best is None or objective < best[0]:
                    best = (objective, rows, evaluation)

    if best is None:
        raise RuntimeError(f"No feasible reference candidate found after {candidate_count} candidates and {skipped} skipped assignments")
    write_solution(output, best[1])
    return {
        "status": "heuristic_feasible",
        "objective": best[0],
        "best_bound": None,
        "candidate_count": candidate_count,
        "feasible_candidate_count": feasible_count,
        "skipped_assignment_count": skipped,
        "output": str(output),
        "evaluation": best[2],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=str(DEFAULT_ENV_DIR))
    parser.add_argument("--output", default="/private/tmp/electric_medical_waste_lrp_solution.csv")
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    try:
        result = solve(Path(args.env_dir), Path(args.output))
    except Exception as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, indent=2), file=sys.stdout)
        raise
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

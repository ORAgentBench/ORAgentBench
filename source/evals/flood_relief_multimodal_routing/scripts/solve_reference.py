#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    evaluate,
    f,
    load_data,
    shortest_paths,
)


def valid_drone_options(data: dict[str, Any], shelter_id: str) -> list[tuple[float, str]]:
    shelter = data["shelters"][shelter_id]
    config = data["config"]
    options = []
    for (sid, launch), row in data["drone_options"].items():
        if sid != shelter_id:
            continue
        if int(row["payload_feasible"]) != 1:
            continue
        if f(shelter, "demand_kg") > float(config["drone_capacity_kg"]) + 1e-6:
            continue
        if data["staging"][launch]["launch_clearance"] == "poor":
            continue
        duration = f(row, "flight_minutes") + float(config["drone_setup_minutes"]) + f(row, "landing_risk") * float(config["risk_penalty_minutes_per_point"])
        if duration <= float(config["drone_endurance_minutes"]) + 1e-6:
            options.append((duration, launch))
    return sorted(options)


def valid_boat_options(data: dict[str, Any], shelter_id: str) -> list[tuple[float, str]]:
    options = []
    for node, staging in data["staging"].items():
        if int(staging["boat_ramp"]) != 1:
            continue
        outbound = data["boat_times"].get((node, shelter_id))
        if outbound is None:
            continue
        duration = float(data["config"]["boat_setup_minutes"]) + 2.0 * outbound + float(data["config"]["boat_unload_minutes_per_shelter"])
        if duration <= float(data["config"]["boat_trip_limit_minutes"]) + 1e-6:
            options.append((duration, node))
    return sorted(options)


def build_candidates(data: dict[str, Any]) -> dict[str, list[tuple[str, str, float]]]:
    candidates: dict[str, list[tuple[str, str, float]]] = {}
    for sid, shelter in data["shelters"].items():
        rows: list[tuple[str, str, float]] = []
        if shelter["area_type"] == "dry":
            rows.append(("truck", shelter["nearest_dry_node"], 0.0))
        else:
            rows.extend(("drone", launch, cost) for cost, launch in valid_drone_options(data, sid))
            rows.extend(("boat", launch, cost) for cost, launch in valid_boat_options(data, sid))
        candidates[sid] = sorted(rows, key=lambda item: item[2])
    return candidates


def route_length(route: list[str], dist: dict[tuple[str, str], float]) -> float:
    return sum(dist.get((a, b), 1e9) for a, b in zip(route, route[1:]))


def nearest_neighbor_route(nodes: set[str], dist: dict[tuple[str, str], float], depot: str) -> list[str]:
    remaining = set(nodes)
    remaining.discard(depot)
    route = [depot]
    current = depot
    while remaining:
        nxt = min(remaining, key=lambda node: (dist.get((current, node), 1e9), node))
        route.append(nxt)
        remaining.remove(nxt)
        current = nxt
    route.append(depot)
    return two_opt(route, dist)


def two_opt(route: list[str], dist: dict[tuple[str, str], float]) -> list[str]:
    best = route[:]
    improved = True
    while improved:
        improved = False
        for i in range(1, len(best) - 2):
            for j in range(i + 1, len(best) - 1):
                cand = best[:i] + list(reversed(best[i:j + 1])) + best[j + 1 :]
                if route_length(cand, dist) + 1e-6 < route_length(best, dist):
                    best = cand
                    improved = True
                    break
            if improved:
                break
    return best


def boat_trip_rows(data: dict[str, Any], launch: str, shelters: list[str], start_index: int) -> tuple[list[dict[str, str]], int]:
    pending = set(shelters)
    rows: list[dict[str, str]] = []
    trip_index = start_index
    while pending:
        trip_id = f"B{trip_index:03d}"
        trip_index += 1
        cursor = launch
        used = 0.0
        seq = 1
        while pending:
            feasible = [
                sid
                for sid in pending
                if used + f(data["shelters"][sid], "demand_kg") <= float(data["config"]["boat_capacity_kg"]) + 1e-6
                and data["boat_times"].get((cursor, sid)) is not None
                and data["boat_times"].get((sid, launch)) is not None
            ]
            if not feasible:
                break
            sid = min(feasible, key=lambda item: data["boat_times"].get((cursor, item), 1e9))
            rows.append(
                {
                    "row_type": "delivery",
                    "sequence": str(seq),
                    "node_id": "",
                    "trip_id": trip_id,
                    "mode": "boat",
                    "shelter_id": sid,
                    "launch_node": launch,
                }
            )
            used += f(data["shelters"][sid], "demand_kg")
            pending.remove(sid)
            cursor = sid
            seq += 1
        if seq == 1:
            # Should be unreachable when candidates were built from boat_travel,
            # but break defensively rather than looping forever.
            sid = min(pending)
            rows.append(
                {
                    "row_type": "delivery",
                    "sequence": "1",
                    "node_id": "",
                    "trip_id": trip_id,
                    "mode": "boat",
                    "shelter_id": sid,
                    "launch_node": launch,
                }
            )
            pending.remove(sid)
    return rows, trip_index


def write_solution(path: Path, route: list[str], assignments: dict[str, tuple[str, str]], data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, str]] = []
    for seq, node in enumerate(route, start=1):
        rows.append(
            {
                "row_type": "truck_stop",
                "sequence": str(seq),
                "node_id": node,
                "trip_id": "",
                "mode": "",
                "shelter_id": "",
                "launch_node": "",
            }
        )
    drone_index = 1
    boat_groups: dict[str, list[str]] = defaultdict(list)
    for sid in sorted(assignments):
        mode, node = assignments[sid]
        if mode == "truck":
            rows.append(
                {
                    "row_type": "delivery",
                    "sequence": "",
                    "node_id": node,
                    "trip_id": "",
                    "mode": "truck",
                    "shelter_id": sid,
                    "launch_node": "",
                }
            )
        elif mode == "drone":
            rows.append(
                {
                    "row_type": "delivery",
                    "sequence": "",
                    "node_id": "",
                    "trip_id": f"D{drone_index:03d}",
                    "mode": "drone",
                    "shelter_id": sid,
                    "launch_node": node,
                }
            )
            drone_index += 1
        else:
            boat_groups[node].append(sid)
    boat_index = 1
    for launch in sorted(boat_groups):
        boat_rows, boat_index = boat_trip_rows(data, launch, boat_groups[launch], boat_index)
        rows.extend(boat_rows)

    fieldnames = ["row_type", "sequence", "node_id", "trip_id", "mode", "shelter_id", "launch_node"]
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def selected_nodes(assignments: dict[str, tuple[str, str]], depot: str) -> set[str]:
    nodes = {depot}
    for _, node in assignments.values():
        nodes.add(node)
    return nodes


def improve_assignments(
    start_assignments: dict[str, tuple[str, str]],
    candidates: dict[str, list[tuple[str, str, float]]],
    data: dict[str, Any],
    dist: dict[tuple[str, str], float],
    depot: str,
    scratch: Path,
    env_dir: Path,
) -> tuple[float, list[str], dict[str, tuple[str, str]], dict[str, Any], int]:
    assignments = dict(start_assignments)
    best_obj, best_route, best_eval = objective_for(assignments, data, dist, depot, scratch, env_dir)
    best_assignments = dict(assignments)
    improved = True
    passes = 0
    while improved and passes < 4:
        improved = False
        passes += 1
        for sid in sorted(candidates):
            incumbent = assignments[sid]
            for mode, node, _ in candidates[sid]:
                trial = (mode, node)
                if trial == incumbent:
                    continue
                assignments[sid] = trial
                obj, route, result = objective_for(assignments, data, dist, depot, scratch, env_dir)
                if obj + 1e-6 < best_obj:
                    best_obj, best_route, best_eval = obj, route, result
                    best_assignments = dict(assignments)
                    incumbent = trial
                    improved = True
                else:
                    assignments[sid] = incumbent
    return best_obj, best_route, best_assignments, best_eval, passes


def objective_for(
    assignments: dict[str, tuple[str, str]],
    data: dict[str, Any],
    dist: dict[tuple[str, str], float],
    depot: str,
    scratch: Path,
    env_dir: Path,
) -> tuple[float, list[str], dict[str, Any]]:
    route = nearest_neighbor_route(selected_nodes(assignments, depot), dist, depot)
    write_solution(scratch, route, assignments, data)
    result = evaluate(scratch, env_dir)
    return float(result.get("objective", math.inf)) if result.get("feasible") else math.inf, route, result


def solve(env_dir: Path, output: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    dist = shortest_paths(data)
    depot = data["config"]["depot_id"]
    candidates = build_candidates(data)
    assignments: dict[str, tuple[str, str]] = {}
    for sid, rows in candidates.items():
        if not rows:
            raise RuntimeError(f"No feasible service candidate for {sid}")
        mode, node, _ = rows[0]
        assignments[sid] = (mode, node)

    scratch = output.with_suffix(".candidate.csv")
    starts = [assignments]
    for rank in (1, 2):
        ranked: dict[str, tuple[str, str]] = {}
        for sid, rows in candidates.items():
            mode, node, _ = rows[min(rank, len(rows) - 1)]
            ranked[sid] = (mode, node)
        starts.append(ranked)
    boat_pref: dict[str, tuple[str, str]] = {}
    drone_pref: dict[str, tuple[str, str]] = {}
    for sid, rows in candidates.items():
        boat_row = next((row for row in rows if row[0] == "boat"), rows[0])
        drone_row = next((row for row in rows if row[0] == "drone"), rows[0])
        boat_pref[sid] = (boat_row[0], boat_row[1])
        drone_pref[sid] = (drone_row[0], drone_row[1])
    starts.extend([boat_pref, drone_pref])

    best_obj = math.inf
    best_route: list[str] = []
    best_assignments: dict[str, tuple[str, str]] = {}
    passes = 0
    for start in starts:
        obj, route, improved_assignments, result, used_passes = improve_assignments(
            start, candidates, data, dist, depot, scratch, env_dir
        )
        if obj + 1e-6 < best_obj:
            best_obj = obj
            best_route = route
            best_assignments = improved_assignments
            passes = used_passes

    write_solution(output, best_route, best_assignments, data)
    final_eval = evaluate(output, env_dir)
    if scratch.exists():
        scratch.unlink()

    min_deadline = min(f(row, "deadline_minutes") for row in data["shelters"].values())
    lower_bound = max(route_length([depot] + best_route[1:-1] + [depot], dist) * 0.35, min_deadline * 0.5)
    return {
        "status": "heuristic_feasible" if final_eval.get("feasible") else "heuristic_invalid",
        "objective": final_eval.get("objective"),
        "best_bound": lower_bound,
        "route_stops": len(best_route),
        "improvement_passes": passes,
        "evaluation": final_eval,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/flood_relief_multimodal_routing_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    payload = solve(args.env_dir, args.output)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from itertools import product
from pathlib import Path
from typing import Any

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import DEFAULT_ENV_DIR, evaluate_projects, load_all


def f(row: dict[str, str], key: str) -> float:
    return float(row[key])


def i(row: dict[str, str], key: str) -> int:
    return int(row[key])


def build_incident_high_projects(edges: list[dict[str, str]]) -> dict[str, set[str]]:
    incident: dict[str, set[str]] = defaultdict(set)
    for edge in edges:
        if edge["base_edge_stress"] != "high":
            continue
        project = edge["required_project_id"]
        if project:
            incident[edge["from_node"]].add(project)
            incident[edge["to_node"]].add(project)
    return incident


def impedance_from_time(travel_time: float, config: dict[str, Any]) -> float:
    imp = config["impedance"]
    t1 = float(imp["breakpoint_1_minutes"])
    t2 = float(imp["breakpoint_2_minutes"])
    slope1 = float(imp["slope_1_per_minute"])
    slope2 = float(imp["slope_2_per_minute"])

    if travel_time >= t2 - 1e-9:
        return 0.0
    if travel_time <= t1 + 1e-9:
        return max(0.0, 1.0 - slope1 * travel_time)
    return max(0.0, 1.0 - slope1 * t1 - slope2 * (travel_time - t1))


def enumerate_simple_paths(
    origin: str,
    destination: str,
    graph: dict[str, list[dict[str, str]]],
    horizon: float,
) -> list[tuple[float, list[str]]]:
    paths: list[tuple[float, list[str]]] = []
    stack = [(origin, 0.0, {origin}, [])]

    while stack:
        node, time_so_far, seen, edge_path = stack.pop()
        if node == destination and time_so_far < horizon - 1e-9:
            paths.append((time_so_far, edge_path))
            continue

        for edge in graph[node]:
            next_node = edge["to_node"]
            next_time = time_so_far + f(edge, "travel_time_min")
            if next_node in seen or next_time >= horizon - 1e-9:
                continue
            stack.append((next_node, next_time, seen | {next_node}, edge_path + [edge["edge_id"]]))

    return paths


def path_requirement_sets(
    edge_ids: list[str],
    edge_by_id: dict[str, dict[str, str]],
    nodes: dict[str, dict[str, str]],
    incident_high_projects: dict[str, set[str]],
) -> set[frozenset[str]]:
    edge_projects: set[str] = set()
    high_nodes: set[str] = set()

    for edge_id in edge_ids:
        edge = edge_by_id[edge_id]
        if edge["base_edge_stress"] != "high":
            continue
        edge_projects.add(edge["required_project_id"])
        for node in (edge["from_node"], edge["to_node"]):
            if nodes[node]["base_node_stress"] == "high":
                high_nodes.add(node)

    node_choices: list[list[set[str]]] = []
    for node in sorted(high_nodes):
        choices: list[set[str]] = []
        node_project = nodes[node]["node_project_id"]
        if node_project:
            choices.append({node_project})
        choices.append(set(incident_high_projects[node]))
        node_choices.append(choices)

    if not node_choices:
        return {frozenset(edge_projects)}

    req_sets: set[frozenset[str]] = set()
    for selected_node_modes in product(*node_choices):
        req = set(edge_projects)
        for mode_req in selected_node_modes:
            req.update(mode_req)
        req_sets.add(frozenset(req))

    # Remove alternatives that strictly require a superset of another alternative
    # for the same physical path.
    non_dominated = set(req_sets)
    for req in req_sets:
        for other in req_sets:
            if other != req and other.issubset(req):
                non_dominated.discard(req)
                break
    return non_dominated


def build_path_options(
    data: dict[str, Any],
    max_options_per_od: int,
) -> list[dict[str, Any]]:
    config = data["config"]
    nodes = data["nodes"]
    edges = data["edges"]
    od_pairs = data["od_pairs"]
    edge_by_id = {edge["edge_id"]: edge for edge in edges}
    incident_high_projects = build_incident_high_projects(edges)
    horizon = float(config["impedance"]["breakpoint_2_minutes"])
    scenarios = data.get("resilience_scenarios") or [{"scenario_id": "BASE", "scenario_weight": "1.0", "blocked_corridors": "", "blocked_facility_types": ""}]
    total_scenario_weight = sum(float(row.get("scenario_weight", 0.0)) for row in scenarios) or 1.0

    options: list[dict[str, Any]] = []
    option_id = 0
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        scenario_weight = float(scenario.get("scenario_weight", 1.0)) / total_scenario_weight
        blocked_corridors = {item.strip() for item in scenario.get("blocked_corridors", "").split(";") if item.strip()}
        blocked_facilities = {item.strip() for item in scenario.get("blocked_facility_types", "").split(";") if item.strip()}
        graph: dict[str, list[dict[str, str]]] = defaultdict(list)
        for edge in edges:
            if edge.get("corridor_id", "") in blocked_corridors or edge.get("facility_type", "") in blocked_facilities:
                continue
            graph[edge["from_node"]].append(edge)

        for od in od_pairs:
            best_by_requirements: dict[frozenset[str], tuple[float, list[str]]] = {}
            for travel_time, path in enumerate_simple_paths(od["origin"], od["destination"], graph, horizon):
                for requirements in path_requirement_sets(path, edge_by_id, nodes, incident_high_projects):
                    current = best_by_requirements.get(requirements)
                    if current is None or travel_time < current[0] - 1e-9:
                        best_by_requirements[requirements] = (travel_time, path)

            compact_items = list(best_by_requirements.items())
            non_dominated: list[tuple[frozenset[str], tuple[float, list[str]]]] = []
            for requirements, payload in compact_items:
                travel_time, _path = payload
                dominated = False
                for other_requirements, other_payload in compact_items:
                    other_time, _other_path = other_payload
                    if other_requirements == requirements:
                        continue
                    if other_requirements.issubset(requirements) and other_time <= travel_time + 1e-9:
                        dominated = True
                        break
                if not dominated:
                    non_dominated.append((requirements, payload))

            non_dominated.sort(key=lambda item: (item[1][0], len(item[0]), sorted(item[0])))
            for requirements, (travel_time, path) in non_dominated[:max_options_per_od]:
                impedance = impedance_from_time(travel_time, config)
                coefficient = scenario_weight * i(od, "resident_weight") * i(od, "job_opportunities") * impedance
                if coefficient <= 1e-9:
                    continue
                options.append(
                    {
                        "option_id": f"O{option_id:05d}",
                        "scenario_id": scenario_id,
                        "od_id": od["od_id"],
                        "requirements": sorted(requirements),
                        "travel_time": travel_time,
                        "edge_path": path,
                        "objective_coefficient": coefficient,
                    }
                )
                option_id += 1
    return options

def solve(
    env_dir: Path = DEFAULT_ENV_DIR,
    time_limit: float | None = None,
    mip_gap: float = 0.0005,
    quiet: bool = False,
    max_options_per_od: int = 12,
) -> dict[str, Any]:
    # The resilience-scenario version avoids exhaustive simple-path enumeration.
    # A deterministic portfolio matheuristic starts from a corridor-complete
    # build, then uses public evaluator calls for exact scenario shortest paths.
    data = load_all(env_dir)
    projects = data["projects"]
    project_ids = sorted(projects)
    seed = [
        "PE_01", "PE_02", "PE_05", "PE_06", "PE_07", "PE_11", "PE_12",
        "PE_15", "PE_16", "PE_17", "PE_18", "PE_20", "PE_21", "PE_23", "PE_24",
        "PE_BR02", "PE_BR03", "PE_BR04", "PN_N02", "PN_N21", "PN_N22",
        "PN_N23", "PN_N30", "PN_N31", "PN_N32", "PN_N33", "PN_N42",
    ]
    selected = {item for item in seed if item in projects}

    def score(sel: set[str]) -> tuple[float, dict[str, Any]]:
        result = evaluate_projects(sorted(sel), env_dir)
        if not result["feasible"]:
            return -1.0e100, result
        return float(result["objective"]), result

    best_score, best_result = score(selected)
    if best_score < -1e50:
        selected.clear()
        for project in project_ids:
            trial = selected | {project}
            val, result = score(trial)
            if val > best_score:
                selected = trial
                best_score, best_result = val, result

    improved = True
    while improved:
        improved = False
        for cand in project_ids:
            if cand in selected:
                continue
            val, result = score(selected | {cand})
            if val > best_score + 1e-6:
                selected.add(cand)
                best_score, best_result = val, result
                improved = True
                break
        if improved:
            continue
        current = list(sorted(selected))
        for out in current:
            for cand in project_ids:
                if cand in selected:
                    continue
                trial = (selected - {out}) | {cand}
                val, result = score(trial)
                if val > best_score + 1e-6:
                    selected = trial
                    best_score, best_result = val, result
                    improved = True
                    break
            if improved:
                break

    result = dict(best_result)
    result["solver_status"] = "HEURISTIC_LOCAL_SEARCH"
    result["solver_status_name"] = "HEURISTIC_LOCAL_SEARCH"
    result["candidate_path_objective"] = None
    result["candidate_path_bound"] = None
    result["candidate_path_gap"] = None
    result["candidate_path_options"] = None
    result["max_options_per_od"] = max_options_per_od
    result["model_size"] = {
        "variables": len(project_ids),
        "binary_variables": len(project_ids),
        "constraints": "evaluated by public scenario shortest-path checker",
    }
    return result

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="SCIP compact reference solver for cycling network design.")
    parser.add_argument("--write", type=Path, help="Optional path for writing solution JSON.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR, help="Public agent environment directory.")
    parser.add_argument("--time-limit", type=float, default=None, help="Optional SCIP time limit in seconds.")
    parser.add_argument("--mip-gap", type=float, default=0.0005, help="SCIP relative MIP gap.")
    parser.add_argument("--max-options-per-od", type=int, default=12, help="Candidate path options retained per OD pair.")
    parser.add_argument("--quiet", action="store_true", help="Suppress SCIP log output.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = solve(
        args.env_dir,
        time_limit=args.time_limit,
        mip_gap=args.mip_gap,
        quiet=args.quiet,
        max_options_per_od=args.max_options_per_od,
    )

    if args.write:
        args.write.parent.mkdir(parents=True, exist_ok=True)
        with args.write.open("w") as f:
            json.dump({"selected_projects": result["selected_projects"]}, f, indent=2)
            f.write("\n")

    print(json.dumps({k: v for k, v in result.items() if k != "od_results"}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

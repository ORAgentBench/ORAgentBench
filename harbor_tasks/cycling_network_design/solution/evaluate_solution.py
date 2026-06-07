#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import heapq
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "cycling_network_design"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
EPS = 1e-8


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def load_all(env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data_dir = env_dir / "data"
    with (data_dir / "config.json").open() as f:
        config = json.load(f)

    nodes = {row["node_id"]: row for row in read_csv(data_dir / "nodes.csv")}
    projects = {row["project_id"]: row for row in read_csv(data_dir / "projects.csv")}
    edges = read_csv(data_dir / "edges.csv")
    od_pairs = read_csv(data_dir / "od_pairs.csv")
    dependencies = read_csv(data_dir / "project_dependencies.csv")
    bridge_feeder_rules = read_csv(data_dir / "bridge_feeder_rules.csv")
    corridor_commitments = read_csv(data_dir / "corridor_commitments.csv")
    scenario_path = data_dir / "resilience_scenarios.csv"
    resilience_scenarios = read_csv(scenario_path) if scenario_path.exists() else [
        {"scenario_id": "BASE", "scenario_weight": "1.0", "blocked_corridors": "", "blocked_facility_types": "", "description": "base"}
    ]

    return {
        "config": config,
        "nodes": nodes,
        "projects": projects,
        "edges": edges,
        "od_pairs": od_pairs,
        "dependencies": dependencies,
        "bridge_feeder_rules": bridge_feeder_rules,
        "corridor_commitments": corridor_commitments,
        "resilience_scenarios": resilience_scenarios,
    }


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


def high_node_is_passable(
    node_id: str,
    nodes: dict[str, dict[str, str]],
    incident_high_projects: dict[str, set[str]],
    selected: set[str],
) -> bool:
    node = nodes[node_id]
    if node["base_node_stress"] != "high":
        return True

    node_project = node["node_project_id"]
    if node_project and node_project in selected:
        return True

    return incident_high_projects[node_id].issubset(selected)


def edge_is_usable(
    edge: dict[str, str],
    nodes: dict[str, dict[str, str]],
    incident_high_projects: dict[str, set[str]],
    selected: set[str],
) -> bool:
    if edge["base_edge_stress"] == "low":
        return True

    required = edge["required_project_id"]
    if not required or required not in selected:
        return False

    return all(
        high_node_is_passable(node_id, nodes, incident_high_projects, selected)
        for node_id in (edge["from_node"], edge["to_node"])
    )


def build_graph(
    nodes: dict[str, dict[str, str]],
    edges: list[dict[str, str]],
    selected: set[str],
    scenario: dict[str, str] | None = None,
) -> dict[str, list[tuple[str, float, str]]]:
    incident = build_incident_high_projects(edges)
    graph = {node_id: [] for node_id in nodes}
    blocked_corridors = set()
    blocked_facilities = set()
    if scenario is not None:
        blocked_corridors = {item.strip() for item in scenario.get("blocked_corridors", "").split(";") if item.strip()}
        blocked_facilities = {item.strip() for item in scenario.get("blocked_facility_types", "").split(";") if item.strip()}
    for edge in edges:
        if edge.get("corridor_id", "") in blocked_corridors or edge.get("facility_type", "") in blocked_facilities:
            continue
        if edge_is_usable(edge, nodes, incident, selected):
            graph[edge["from_node"]].append(
                (edge["to_node"], f(edge, "travel_time_min"), edge["edge_id"])
            )
    return graph


def dijkstra(graph: dict[str, list[tuple[str, float, str]]], source: str) -> dict[str, float]:
    distances = {source: 0.0}
    queue = [(0.0, source)]

    while queue:
        dist, node = heapq.heappop(queue)
        if dist > distances[node] + EPS:
            continue

        for next_node, weight, _edge_id in graph[node]:
            next_dist = dist + weight
            if next_dist + EPS < distances.get(next_node, float("inf")):
                distances[next_node] = next_dist
                heapq.heappush(queue, (next_dist, next_node))

    return distances


def impedance_from_time(travel_time: float | None, config: dict[str, Any]) -> float:
    imp = config["impedance"]
    t1 = float(imp["breakpoint_1_minutes"])
    t2 = float(imp["breakpoint_2_minutes"])
    slope1 = float(imp["slope_1_per_minute"])
    slope2 = float(imp["slope_2_per_minute"])

    if travel_time is None or travel_time >= t2 - EPS:
        return 0.0
    if travel_time <= t1 + EPS:
        return max(0.0, 1.0 - slope1 * travel_time)
    return max(0.0, 1.0 - slope1 * t1 - slope2 * (travel_time - t1))


def budget_summary(projects: dict[str, dict[str, str]], selected: set[str]) -> dict[str, float | int]:
    selected_rows = [projects[p] for p in selected if p in projects]
    capex = sum(f(row, "capex_mcad") for row in selected_rows)
    equity_capex = sum(f(row, "capex_mcad") for row in selected_rows if i(row, "equity_priority") == 1)

    return {
        "edge_cost_km_equivalent": round(
            sum(f(row, "cost_km_equivalent") for row in selected_rows if row["project_type"] == "edge_upgrade"),
            6,
        ),
        "node_cost_km_equivalent": round(
            sum(f(row, "cost_km_equivalent") for row in selected_rows if row["project_type"] == "node_treatment"),
            6,
        ),
        "capex_mcad": round(capex, 6),
        "selected_project_count": len(selected_rows),
        "downtown_disruption_project_count": sum(
            1 for row in selected_rows if row["disruption_zone"] == "downtown"
        ),
        "equity_capex_mcad": round(equity_capex, 6),
        "equity_capex_fraction": round(equity_capex / capex, 6) if capex > EPS else 0.0,
    }


def check_feasibility(
    config: dict[str, Any],
    projects: dict[str, dict[str, str]],
    dependencies: list[dict[str, str]],
    selected: set[str],
) -> tuple[list[str], dict[str, float | int]]:
    errors: list[str] = []
    unknown = sorted(selected - set(projects))
    if unknown:
        errors.append(f"Unknown project IDs: {', '.join(unknown)}")

    known_selected = selected - set(unknown)
    summary = budget_summary(projects, known_selected)

    if summary["edge_cost_km_equivalent"] > float(config["edge_budget_km_equivalent"]) + EPS:
        errors.append(
            "Edge-upgrade budget exceeded: "
            f"{summary['edge_cost_km_equivalent']:.6f} > {float(config['edge_budget_km_equivalent']):.6f}"
        )
    if summary["node_cost_km_equivalent"] > float(config["node_budget_km_equivalent"]) + EPS:
        errors.append(
            "Node-treatment budget exceeded: "
            f"{summary['node_cost_km_equivalent']:.6f} > {float(config['node_budget_km_equivalent']):.6f}"
        )
    if summary["capex_mcad"] > float(config["capex_budget_mcad"]) + EPS:
        errors.append(
            f"Capital budget exceeded: {summary['capex_mcad']:.6f} > {float(config['capex_budget_mcad']):.6f}"
        )
    if summary["selected_project_count"] > int(config["max_total_projects"]):
        errors.append(
            "Too many projects selected: "
            f"{summary['selected_project_count']} > {int(config['max_total_projects'])}"
        )
    if summary["downtown_disruption_project_count"] > int(config["max_downtown_disruption_projects"]):
        errors.append(
            "Downtown disruption limit exceeded: "
            f"{summary['downtown_disruption_project_count']} > {int(config['max_downtown_disruption_projects'])}"
        )

    min_fraction = float(config["min_equity_capex_fraction"])
    if summary["capex_mcad"] > EPS and summary["equity_capex_mcad"] + EPS < min_fraction * summary["capex_mcad"]:
        errors.append(
            "Equity-priority capital share too low: "
            f"{summary['equity_capex_fraction']:.6f} < {min_fraction:.6f}"
        )

    for dep in dependencies:
        project = dep["project_id"]
        required = dep["requires_project_id"]
        if project in known_selected and required not in known_selected:
            note = dep.get("rule_note", "")
            suffix = f" ({note})" if note else ""
            errors.append(f"Dependency violated: {project} requires {required}{suffix}")
    return errors, summary


def evaluate_projects(selected_projects: list[str], env_dir: Path = DEFAULT_ENV_DIR) -> dict[str, Any]:
    data = load_all(env_dir)
    config = data["config"]
    nodes = data["nodes"]
    projects = data["projects"]
    edges = data["edges"]
    od_pairs = data["od_pairs"]
    dependencies = data["dependencies"]

    selected = set(selected_projects)
    errors, summary = check_feasibility(config, projects, dependencies, selected)
    known_selected = selected & set(projects)
    for rule in data["bridge_feeder_rules"]:
        bridge = rule["bridge_project_id"]
        if bridge not in known_selected:
            continue
        eligible = [project.strip() for project in rule["eligible_project_ids"].split(";") if project.strip()]
        count = sum(1 for project in eligible if project in known_selected)
        needed = int(rule["min_selected"])
        if count < needed:
            errors.append(
                f"Bridge feeder rule {bridge}/{rule['side']} has {count} selected feeder projects, below {needed}"
            )
    for rule in data["corridor_commitments"]:
        corridor = rule["corridor_id"]
        selected_count = sum(
            1 for project_id in known_selected if projects[project_id]["corridor_id"] == corridor
        )
        needed = int(rule["min_selected_projects"])
        if selected_count < needed:
            errors.append(f"Corridor commitment {corridor} has {selected_count} selected projects, below {needed}")
    od_results: list[dict[str, Any]] = []
    objective = 0.0
    equity_objective = 0.0
    reachable_od_count = 0
    total_impedance = 0.0
    scenario_summaries: dict[str, Any] = {}

    scenarios = data.get("resilience_scenarios") or [{"scenario_id": "BASE", "scenario_weight": "1.0", "blocked_corridors": "", "blocked_facility_types": ""}]
    total_weight = sum(float(row.get("scenario_weight", 0.0)) for row in scenarios) or 1.0
    for scenario in scenarios:
        scenario_id = scenario["scenario_id"]
        scenario_weight = float(scenario.get("scenario_weight", 1.0)) / total_weight
        graph = build_graph(nodes, edges, known_selected, scenario)
        distances_by_origin: dict[str, dict[str, float]] = {}
        scenario_objective = 0.0
        scenario_reachable = 0
        scenario_impedance = 0.0
        for od in od_pairs:
            origin = od["origin"]
            destination = od["destination"]
            if origin not in distances_by_origin:
                distances_by_origin[origin] = dijkstra(graph, origin)

            shortest = distances_by_origin[origin].get(destination)
            impedance = impedance_from_time(shortest, config)
            contribution = i(od, "resident_weight") * i(od, "job_opportunities") * impedance
            weighted_contribution = scenario_weight * contribution
            objective += weighted_contribution
            scenario_objective += contribution
            total_impedance += scenario_weight * impedance
            scenario_impedance += impedance
            if i(od, "origin_equity_priority") == 1:
                equity_objective += weighted_contribution
            if impedance > EPS:
                reachable_od_count += 1
                scenario_reachable += 1

            od_results.append(
                {
                    "scenario_id": scenario_id,
                    "od_id": od["od_id"],
                    "origin": origin,
                    "destination": destination,
                    "shortest_time_min": round(shortest, 6) if shortest is not None else None,
                    "impedance": round(impedance, 9),
                    "scenario_weight": round(scenario_weight, 6),
                    "contribution": round(contribution, 6),
                    "weighted_contribution": round(weighted_contribution, 6),
                }
            )
        scenario_summaries[scenario_id] = {
            "objective": round(scenario_objective, 6),
            "reachable_od_count": scenario_reachable,
            "average_impedance": round(scenario_impedance / len(od_pairs), 9) if od_pairs else 0.0,
            "weight": round(scenario_weight, 6),
        }

    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors,
        "selected_projects": sorted(selected),
        "budgets": summary,
        "objective": round(objective, 6) if feasible else None,
        "reachable_od_count": reachable_od_count if feasible else None,
        "average_impedance": round(total_impedance / len(od_pairs), 9) if feasible else None,
        "scenario_summaries": scenario_summaries if feasible else {},
        "equity_origin_objective": round(equity_objective, 6) if feasible else None,
        "od_results": od_results if feasible else [],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate a cycling network project selection.")
    parser.add_argument("--solution", type=Path, help="Path to solution JSON.")
    parser.add_argument("--projects", nargs="*", default=None, help="Project IDs selected.")
    parser.add_argument("--summary-only", action="store_true", help="Hide per-OD details.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR, help="Public agent environment directory.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    if args.solution:
        with args.solution.open() as f:
            selected_projects = json.load(f)["selected_projects"]
    else:
        selected_projects = args.projects or []

    result = evaluate_projects(selected_projects, args.env_dir)
    if args.summary_only:
        result = {k: v for k, v in result.items() if k != "od_results"}
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

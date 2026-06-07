#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Any


ENV_NAME = "robust_kidney_exchange_clearing"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def coerce(row: dict[str, str]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in row.items():
        text = "" if value is None else value.strip()
        if text == "":
            result[key] = text
            continue
        try:
            result[key] = int(text) if "." not in text and "e" not in text.lower() else float(text)
        except ValueError:
            result[key] = text
    return result


def number(value: Any, default: float | None = None) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        if default is None:
            raise
        return default
    if not math.isfinite(result):
        if default is None:
            raise ValueError(f"non-finite number: {value!r}")
        return default
    return result


def load_data(env_dir: Path) -> dict[str, Any]:
    data_dir = env_dir / "data"
    config = json.loads((data_dir / "config.json").read_text(encoding="utf-8"))
    hospitals = {row["hospital_id"]: coerce(row) for row in read_csv(data_dir / "hospitals.csv")}
    days = {row["day_id"]: coerce(row) for row in read_csv(data_dir / "planning_days.csv")}
    day_order = [row["day_id"] for row in sorted(days.values(), key=lambda row: int(row["day_index"]))]
    regions = {row["region"]: coerce(row) for row in read_csv(data_dir / "region_policy.csv")}
    pairs = {row["pair_id"]: coerce(row) for row in read_csv(data_dir / "patient_pairs.csv")}
    altruists = {row["donor_id"]: coerce(row) for row in read_csv(data_dir / "altruistic_donors.csv")}
    edges = {row["edge_id"]: coerce(row) for row in read_csv(data_dir / "donor_edges.csv")}
    edge_by_nodes = {(row["donor_id"], row["recipient_pair_id"]): row for row in edges.values()}
    surgical_teams = {
        (row["hospital_id"], row["day_id"]): coerce(row)
        for row in read_csv(data_dir / "surgical_teams.csv")
    }
    courier_lanes = {
        (row["donor_region"], row["recipient_region"], row["day_id"]): coerce(row)
        for row in read_csv(data_dir / "courier_lanes.csv")
    }
    stress = [coerce(row) for row in read_csv(data_dir / "stress_scenarios.csv")]
    return {
        "config": config,
        "hospitals": hospitals,
        "days": days,
        "day_order": day_order,
        "regions": regions,
        "pairs": pairs,
        "altruists": altruists,
        "edges": edges,
        "edge_by_nodes": edge_by_nodes,
        "surgical_teams": surgical_teams,
        "courier_lanes": courier_lanes,
        "stress": stress,
    }


def parse_solution(path: Path) -> tuple[dict[str, Any] | None, list[str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return None, [f"Could not parse solution JSON: {exc}"]
    if not isinstance(payload, dict):
        return None, ["Top-level solution must be a JSON object."]
    return payload, []


def donor_hospital(data: dict[str, Any], donor_id: str) -> str:
    if donor_id in data["pairs"]:
        return str(data["pairs"][donor_id]["hospital_id"])
    return str(data["altruists"][donor_id]["hospital_id"])


def donor_region(data: dict[str, Any], donor_id: str) -> str:
    if donor_id in data["pairs"]:
        return str(data["pairs"][donor_id]["region"])
    return str(data["altruists"][donor_id]["region"])


def edge_success(edge: dict[str, Any], scenario: dict[str, Any]) -> float:
    failure = number(edge["failure_probability"]) * number(scenario["failure_multiplier"])
    if number(edge["travel_hours"]) > 4.5:
        failure += number(scenario["long_courier_additive"])
    failure = min(0.86, max(0.02, failure))
    return 1.0 - failure


def structure_score(data: dict[str, Any], edges: list[dict[str, Any]], kind: str) -> float:
    config = data["config"]
    scenario_values: list[float] = []
    travel_cost = number(config["travel_cost_per_hour"]) * sum(number(edge["travel_hours"]) for edge in edges)
    for scenario in data["stress"]:
        if kind == "cycle":
            prob_all = 1.0
            total_value = 0.0
            for edge in edges:
                prob_all *= edge_success(edge, scenario)
                total_value += number(edge["transplant_value"]) * number(scenario["value_multiplier"])
            value = prob_all * total_value - number(config["cycle_cancel_penalty"]) * (1.0 - prob_all) * len(edges)
            if len(edges) == 3:
                donors = {str(edge["donor_id"]) for edge in edges}
                recipients = {str(edge["recipient_pair_id"]) for edge in edges}
                embedded = sum(
                    1
                    for edge in edges
                    if (str(edge["recipient_pair_id"]), str(edge["donor_id"])) in data["edge_by_nodes"]
                    and str(edge["donor_id"]) in recipients
                    and str(edge["recipient_pair_id"]) in donors
                )
                if embedded >= 2:
                    value += number(config["embedded_two_cycle_bonus"])
        else:
            running = 1.0
            value = 0.0
            for edge in edges:
                running *= edge_success(edge, scenario)
                value += running * number(edge["transplant_value"]) * number(scenario["value_multiplier"])
                value -= number(config["chain_break_penalty"]) * (1.0 - running)
        scenario_values.append(value - travel_cost)
    mean_value = sum(number(s["probability"]) * val for s, val in zip(data["stress"], scenario_values))
    worst = min(scenario_values)
    best = max(scenario_values)
    return mean_value - number(config["tail_risk_weight"]) * (best - worst)


def day_for_link(data: dict[str, Any], start_day: str, link_index: int, kind: str) -> str | None:
    if kind == "cycle":
        return start_day
    offset = link_index // int(data["config"]["chain_links_per_day"])
    day_index = data["day_order"].index(start_day) + offset
    if day_index >= len(data["day_order"]):
        return None
    return data["day_order"][day_index]


def validate_rows(rows: Any, row_id: str, label: str, errors: list[str]) -> list[dict[str, Any]]:
    if rows is None:
        return []
    if not isinstance(rows, list):
        errors.append(f"{label} must be a list.")
        return []
    seen: set[str] = set()
    clean: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            errors.append(f"{label}[{index}] must be an object.")
            continue
        identifier = row.get(row_id)
        if not isinstance(identifier, str) or not identifier:
            errors.append(f"{label}[{index}] missing {row_id}.")
            continue
        if identifier in seen:
            errors.append(f"Duplicate {label} id {identifier}.")
            continue
        seen.add(identifier)
        clean.append(row)
    return clean


def evaluate(solution_path: Path, env_dir: Path) -> dict[str, Any]:
    data = load_data(env_dir)
    config = data["config"]
    errors: list[str] = []
    payload, parse_errors = parse_solution(solution_path)
    errors.extend(parse_errors)
    if payload is None:
        return result_payload(errors)

    cycle_rows = validate_rows(payload.get("cycles", []), "cycle_id", "cycles", errors)
    chain_rows = validate_rows(payload.get("chains", []), "chain_id", "chains", errors)

    used_pairs: set[str] = set()
    used_altruists: set[str] = set()
    retrieval = defaultdict(int)
    transplant = defaultdict(int)
    lab = defaultdict(int)
    senior_team = defaultdict(int)
    pediatric_team = defaultdict(int)
    courier_lane = defaultdict(int)
    region_transplants = defaultdict(int)
    region_exports = defaultdict(int)
    region_imports = defaultdict(int)
    high_sensitized = 0
    pediatric = 0
    profit = 0.0
    selected_edges = 0

    def add_structure(kind: str, structure_id: str, day_id: str, donor_start: str, sequence: Any) -> None:
        nonlocal high_sensitized, pediatric, profit, selected_edges
        if day_id not in data["days"]:
            errors.append(f"{kind} {structure_id} uses unknown day {day_id}.")
            return
        if not isinstance(sequence, list) or not sequence:
            errors.append(f"{kind} {structure_id} must provide a nonempty pair_sequence list.")
            return
        if len(sequence) != len(set(sequence)):
            errors.append(f"{kind} {structure_id} repeats a pair inside the same structure.")
            return
        if kind == "cycle" and not (2 <= len(sequence) <= int(config["cycle_max_length"])):
            errors.append(f"Cycle {structure_id} length must be 2..{config['cycle_max_length']}.")
            return
        if kind == "chain" and not (1 <= len(sequence) <= int(config["chain_max_length"])):
            errors.append(f"Chain {structure_id} length must be 1..{config['chain_max_length']}.")
            return
        if kind == "chain":
            if donor_start not in data["altruists"]:
                errors.append(f"Chain {structure_id} uses unknown altruistic donor {donor_start}.")
                return
            if donor_start in used_altruists:
                errors.append(f"Altruistic donor {donor_start} is used more than once.")
                return
            if data["day_order"].index(day_id) < data["day_order"].index(str(data["altruists"][donor_start]["available_day"])):
                errors.append(f"Chain {structure_id} starts before altruistic donor {donor_start} is available.")
                return
        edge_list: list[dict[str, Any]] = []
        for position, pair_id in enumerate(sequence):
            if pair_id not in data["pairs"]:
                errors.append(f"{kind} {structure_id} uses unknown pair {pair_id}.")
                return
            if pair_id in used_pairs:
                errors.append(f"Pair {pair_id} is selected more than once.")
                return
            donor_id = sequence[position - 1] if kind == "cycle" else (donor_start if position == 0 else sequence[position - 1])
            edge = data["edge_by_nodes"].get((donor_id, pair_id))
            if edge is None:
                errors.append(f"{kind} {structure_id} missing compatibility arc {donor_id}->{pair_id}.")
                return
            recip = data["pairs"][pair_id]
            if number(edge["travel_hours"]) > number(recip["max_travel_hours"]) + 1e-9:
                errors.append(f"{kind} {structure_id} arc {donor_id}->{pair_id} exceeds recipient travel limit.")
            donor_h = donor_hospital(data, donor_id)
            if int(edge["late_courier_required"]) and not int(data["hospitals"][donor_h]["can_ship_late"]):
                errors.append(f"{kind} {structure_id} arc {donor_id}->{pair_id} needs late courier from non-enabled hospital {donor_h}.")
            link_day = day_for_link(data, day_id, position, kind)
            if link_day is None:
                errors.append(f"{kind} {structure_id} does not fit within the planning-day horizon.")
                return
            recipient_h = str(recip["hospital_id"])
            retrieval[(donor_h, link_day)] += 1
            transplant[(recipient_h, link_day)] += 1
            if int(edge["virtual_crossmatch_score"]) < int(config["risky_crossmatch_threshold"]):
                lab[(str(recip["region"]), link_day)] += 1
            if (
                str(recip["priority_tier"]) == "critical"
                or int(recip["cpra"]) >= int(config["highly_sensitized_cpra"])
                or int(edge["virtual_crossmatch_score"]) < int(config["risky_crossmatch_threshold"])
            ):
                senior_team[(recipient_h, link_day)] += 1
            if int(recip["pediatric"]):
                pediatric_team[(recipient_h, link_day)] += 1
            donor_r = donor_region(data, donor_id)
            recip_r = str(recip["region"])
            region_transplants[recip_r] += 1
            if donor_r != recip_r:
                region_exports[donor_r] += 1
                region_imports[recip_r] += 1
                courier_lane[(donor_r, recip_r, link_day)] += 1
            edge_list.append(edge)
        for pair_id in sequence:
            used_pairs.add(pair_id)
            pair = data["pairs"][pair_id]
            if int(pair["cpra"]) >= int(config["highly_sensitized_cpra"]):
                high_sensitized += 1
            if int(pair["pediatric"]):
                pediatric += 1
        if kind == "chain":
            used_altruists.add(donor_start)
        selected_edges += len(edge_list)
        profit += structure_score(data, edge_list, kind)

    for row in cycle_rows:
        add_structure("cycle", str(row["cycle_id"]), str(row.get("day_id", "")), "", row.get("pair_sequence"))
    for row in chain_rows:
        add_structure(
            "chain",
            str(row["chain_id"]),
            str(row.get("start_day_id", "")),
            str(row.get("altruistic_donor_id", "")),
            row.get("pair_sequence"),
        )

    for hospital_id, hospital in data["hospitals"].items():
        for day_id in data["day_order"]:
            if retrieval[(hospital_id, day_id)] > int(hospital["retrieval_capacity_per_day"]):
                errors.append(f"{hospital_id} retrieval capacity exceeded on {day_id}: {retrieval[(hospital_id, day_id)]}.")
            if transplant[(hospital_id, day_id)] > int(hospital["transplant_capacity_per_day"]):
                errors.append(f"{hospital_id} transplant capacity exceeded on {day_id}: {transplant[(hospital_id, day_id)]}.")
            team = data["surgical_teams"].get((hospital_id, day_id))
            if team is None:
                errors.append(f"Missing surgical team capacity row for {hospital_id} on {day_id}.")
            else:
                if senior_team[(hospital_id, day_id)] > int(team["senior_team_capacity"]):
                    errors.append(
                        f"{hospital_id} senior transplant team capacity exceeded on {day_id}: "
                        f"{senior_team[(hospital_id, day_id)]} > {team['senior_team_capacity']}."
                    )
                if pediatric_team[(hospital_id, day_id)] > int(team["pediatric_team_capacity"]):
                    errors.append(
                        f"{hospital_id} pediatric transplant team capacity exceeded on {day_id}: "
                        f"{pediatric_team[(hospital_id, day_id)]} > {team['pediatric_team_capacity']}."
                    )
    for region, policy in data["regions"].items():
        for day_id in data["day_order"]:
            capacity = sum(int(h["lab_capacity_per_day"]) for h in data["hospitals"].values() if h["region"] == region)
            if lab[(region, day_id)] > capacity:
                errors.append(f"{region} immunology lab capacity exceeded on {day_id}: {lab[(region, day_id)]}.")
        if region_transplants[region] < int(policy["min_transplants"]):
            errors.append(f"{region} regional transplant floor not met: {region_transplants[region]} < {policy['min_transplants']}.")
        net_deficit = region_exports[region] - region_imports[region]
        if net_deficit > int(policy["max_net_export_deficit"]):
            errors.append(f"{region} net export deficit {net_deficit} exceeds limit {policy['max_net_export_deficit']}.")
    for key, used in courier_lane.items():
        lane = data["courier_lanes"].get(key)
        if lane is None:
            errors.append(f"Missing courier lane capacity row for {key[0]}->{key[1]} on {key[2]}.")
        elif used > int(lane["max_shipments"]):
            errors.append(f"Courier lane {key[0]}->{key[1]} capacity exceeded on {key[2]}: {used} > {lane['max_shipments']}.")
    if high_sensitized < int(config["min_highly_sensitized_transplants"]):
        errors.append(f"Highly sensitized transplant floor not met: {high_sensitized} < {config['min_highly_sensitized_transplants']}.")
    if pediatric < int(config["min_pediatric_transplants"]):
        errors.append(f"Pediatric transplant floor not met: {pediatric} < {config['min_pediatric_transplants']}.")
    if len(chain_rows) > int(config.get("max_active_chains", 999999)):
        errors.append(f"Too many active altruistic chains: {len(chain_rows)} > {config['max_active_chains']}.")

    feasible = not errors
    return {
        "feasible": feasible,
        "errors": errors[:200],
        "error_count": len(errors),
        "profit": profit if feasible else None,
        "objective": profit if feasible else None,
        "selected_transplants": selected_edges if feasible else 0,
        "selected_cycles": len(cycle_rows),
        "selected_chains": len(chain_rows),
        "highly_sensitized_transplants": high_sensitized,
        "pediatric_transplants": pediatric,
        "regional_transplants": dict(region_transplants),
        "senior_team_cases": sum(senior_team.values()) if feasible else None,
        "pediatric_team_cases": sum(pediatric_team.values()) if feasible else None,
        "cross_region_shipments": sum(courier_lane.values()) if feasible else None,
    }


def result_payload(errors: list[str]) -> dict[str, Any]:
    return {"feasible": False, "errors": errors[:200], "error_count": len(errors), "profit": None}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True)
    parser.add_argument("--env-dir", default=str(DEFAULT_ENV_DIR))
    args = parser.parse_args()
    print(json.dumps(evaluate(Path(args.solution), Path(args.env_dir)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

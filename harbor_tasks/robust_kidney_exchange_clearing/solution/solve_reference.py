#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from evaluate_solution import day_for_link, load_data, structure_score


_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    DEFAULT_ENV_DIR = _THIS_FILE.parents[3] / "agent_envs" / "robust_kidney_exchange_clearing"
else:
    DEFAULT_ENV_DIR = Path("/app")


def edge_allowed(data: dict[str, Any], edge: dict[str, Any]) -> bool:
    recipient = data["pairs"][str(edge["recipient_pair_id"])]
    if float(edge["travel_hours"]) > float(recipient["max_travel_hours"]) + 1e-9:
        return False
    donor_hospital = str(edge["donor_hospital_id"])
    if int(edge["late_courier_required"]) and not int(data["hospitals"][donor_hospital]["can_ship_late"]):
        return False
    return True


def top_successors(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    limit = int(data["config"].get("candidate_successor_limit", 14))
    outgoing: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for edge in data["edges"].values():
        if not edge_allowed(data, edge):
            continue
        success = 1.0 - float(edge["failure_probability"])
        merit = float(edge["transplant_value"]) * success - 3.5 * float(edge["travel_hours"])
        outgoing[str(edge["donor_id"])].append((merit, edge))
    result: dict[str, list[dict[str, Any]]] = {}
    for donor_id, rows in outgoing.items():
        result[donor_id] = [edge for _, edge in sorted(rows, key=lambda item: item[0], reverse=True)[:limit]]
    return result


def canonical_cycle(seq: tuple[str, ...]) -> tuple[str, ...]:
    rotations = [seq[i:] + seq[:i] for i in range(len(seq))]
    return min(rotations)


def enumerate_base_structures(data: dict[str, Any]) -> list[dict[str, Any]]:
    outgoing = top_successors(data)
    edge_by_nodes = data["edge_by_nodes"]
    structures: list[dict[str, Any]] = []
    seen_cycles: set[tuple[str, ...]] = set()
    pair_ids = sorted(data["pairs"])

    for a in pair_ids:
        for edge_ab in outgoing.get(a, []):
            b = str(edge_ab["recipient_pair_id"])
            if b == a or (b, a) not in edge_by_nodes:
                continue
            cyc = canonical_cycle((a, b))
            if cyc in seen_cycles:
                continue
            seen_cycles.add(cyc)
            sequence = (a, b)
            edges = [edge_by_nodes[(sequence[-1], sequence[0])]]
            edges += [edge_by_nodes[(sequence[i], sequence[i + 1])] for i in range(len(sequence) - 1)]
            if not all(edge_allowed(data, edge) for edge in edges):
                continue
            structures.append({"kind": "cycle", "sequence": list(sequence), "edges": edges})

    for a in pair_ids:
        for edge_ab in outgoing.get(a, []):
            b = str(edge_ab["recipient_pair_id"])
            if b == a:
                continue
            for edge_bc in outgoing.get(b, []):
                c = str(edge_bc["recipient_pair_id"])
                if c in {a, b}:
                    continue
                if (c, a) not in edge_by_nodes:
                    continue
                cyc = canonical_cycle((a, b, c))
                if cyc in seen_cycles:
                    continue
                seen_cycles.add(cyc)
                sequence = (a, b, c)
                edges = [edge_by_nodes[(sequence[-1], sequence[0])]]
                edges += [edge_by_nodes[(sequence[i], sequence[i + 1])] for i in range(len(sequence) - 1)]
                if not all(edge_allowed(data, edge) for edge in edges):
                    continue
                structures.append({"kind": "cycle", "sequence": list(sequence), "edges": edges})

    max_len = int(data["config"]["chain_max_length"])
    for altruist_id in sorted(data["altruists"]):
        stack: list[tuple[str, list[str], list[dict[str, Any]]]] = [(altruist_id, [], [])]
        while stack:
            donor_id, sequence, edges = stack.pop()
            if sequence:
                structures.append(
                    {
                        "kind": "chain",
                        "altruist": altruist_id,
                        "sequence": list(sequence),
                        "edges": list(edges),
                    }
                )
            if len(sequence) >= max_len:
                continue
            for edge in outgoing.get(donor_id, []):
                nxt = str(edge["recipient_pair_id"])
                if nxt in sequence:
                    continue
                stack.append((nxt, sequence + [nxt], edges + [edge]))

    return structures


def candidate_resources(data: dict[str, Any], structure: dict[str, Any], day_id: str) -> dict[str, Any] | None:
    retrieval = defaultdict(int)
    transplant = defaultdict(int)
    lab = defaultdict(int)
    senior_team = defaultdict(int)
    pediatric_team = defaultdict(int)
    courier_lane = defaultdict(int)
    region_transplants = defaultdict(int)
    exports = defaultdict(int)
    imports = defaultdict(int)
    high = 0
    pediatric = 0
    for position, edge in enumerate(structure["edges"]):
        link_day = day_for_link(data, day_id, position, structure["kind"])
        if link_day is None:
            return None
        donor_h = str(edge["donor_hospital_id"])
        recip_h = str(edge["recipient_hospital_id"])
        retrieval[(donor_h, link_day)] += 1
        transplant[(recip_h, link_day)] += 1
        if int(edge["virtual_crossmatch_score"]) < int(data["config"]["risky_crossmatch_threshold"]):
            lab[(str(edge["recipient_region"]), link_day)] += 1
        recipient = data["pairs"][str(edge["recipient_pair_id"])]
        if (
            str(recipient["priority_tier"]) == "critical"
            or int(recipient["cpra"]) >= int(data["config"]["highly_sensitized_cpra"])
            or int(edge["virtual_crossmatch_score"]) < int(data["config"]["risky_crossmatch_threshold"])
        ):
            senior_team[(recip_h, link_day)] += 1
        if int(recipient["pediatric"]):
            pediatric_team[(recip_h, link_day)] += 1
        donor_r = str(edge["donor_region"])
        recip_r = str(edge["recipient_region"])
        region_transplants[recip_r] += 1
        if donor_r != recip_r:
            exports[donor_r] += 1
            imports[recip_r] += 1
            courier_lane[(donor_r, recip_r, link_day)] += 1
    for pair_id in structure["sequence"]:
        pair = data["pairs"][pair_id]
        if int(pair["cpra"]) >= int(data["config"]["highly_sensitized_cpra"]):
            high += 1
        if int(pair["pediatric"]):
            pediatric += 1
    return {
        "retrieval": dict(retrieval),
        "transplant": dict(transplant),
        "lab": dict(lab),
        "senior_team": dict(senior_team),
        "pediatric_team": dict(pediatric_team),
        "courier_lane": dict(courier_lane),
        "region_transplants": dict(region_transplants),
        "exports": dict(exports),
        "imports": dict(imports),
        "high": high,
        "pediatric": pediatric,
    }


def build_candidates(data: dict[str, Any]) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for index, structure in enumerate(enumerate_base_structures(data), 1):
        base_score = structure_score(data, structure["edges"], structure["kind"])
        if base_score <= 0:
            continue
        for day_id in data["day_order"]:
            if structure["kind"] == "chain":
                available = str(data["altruists"][structure["altruist"]]["available_day"])
                if data["day_order"].index(day_id) < data["day_order"].index(available):
                    continue
            resources = candidate_resources(data, structure, day_id)
            if resources is None:
                continue
            candidates.append(
                {
                    "id": f"K{len(candidates)+1:05d}",
                    "base_index": index,
                    "kind": structure["kind"],
                    "sequence": structure["sequence"],
                    "altruist": structure.get("altruist"),
                    "day_id": day_id,
                    "score": base_score,
                    "resources": resources,
                }
            )
    candidates.sort(key=lambda row: row["score"], reverse=True)
    return candidates[: int(data["config"].get("max_candidate_structures", 24000))]


def solve_set_packing(data: dict[str, Any], candidates: list[dict[str, Any]], time_limit: float, mip_gap: float) -> tuple[list[dict[str, Any]], str, float | None]:
    from pyscipopt import Model, quicksum

    model = Model("robust_kidney_exchange_clearing")
    model.hideOutput()
    model.setParam("limits/time", max(1.0, time_limit))
    model.setParam("limits/gap", max(0.0, mip_gap))
    x = {i: model.addVar(vtype="B", name=candidates[i]["id"]) for i in range(len(candidates))}

    by_pair = defaultdict(list)
    by_altruist = defaultdict(list)
    retrieval = defaultdict(list)
    transplant = defaultdict(list)
    lab = defaultdict(list)
    senior_team = defaultdict(list)
    pediatric_team = defaultdict(list)
    courier_lane = defaultdict(list)
    region_trans = defaultdict(list)
    exports = defaultdict(list)
    imports = defaultdict(list)
    high_terms = []
    pediatric_terms = []

    for i, cand in enumerate(candidates):
        for pair_id in cand["sequence"]:
            by_pair[pair_id].append(i)
        if cand["kind"] == "chain":
            by_altruist[cand["altruist"]].append(i)
        res = cand["resources"]
        for key, value in res["retrieval"].items():
            retrieval[key].append((i, value))
        for key, value in res["transplant"].items():
            transplant[key].append((i, value))
        for key, value in res["lab"].items():
            lab[key].append((i, value))
        for key, value in res["senior_team"].items():
            senior_team[key].append((i, value))
        for key, value in res["pediatric_team"].items():
            pediatric_team[key].append((i, value))
        for key, value in res["courier_lane"].items():
            courier_lane[key].append((i, value))
        for key, value in res["region_transplants"].items():
            region_trans[key].append((i, value))
        for key, value in res["exports"].items():
            exports[key].append((i, value))
        for key, value in res["imports"].items():
            imports[key].append((i, value))
        if res["high"]:
            high_terms.append((i, res["high"]))
        if res["pediatric"]:
            pediatric_terms.append((i, res["pediatric"]))

    for pair_id, idxs in by_pair.items():
        model.addCons(quicksum(x[i] for i in idxs) <= 1, name=f"pair_{pair_id}")
    for donor_id, idxs in by_altruist.items():
        model.addCons(quicksum(x[i] for i in idxs) <= 1, name=f"altruist_{donor_id}")
    chain_idxs = [i for i, cand in enumerate(candidates) if cand["kind"] == "chain"]
    model.addCons(quicksum(x[i] for i in chain_idxs) <= int(data["config"].get("max_active_chains", len(chain_idxs))), name="max_active_chains")
    for (hospital_id, day_id), idxs in retrieval.items():
        cap = int(data["hospitals"][hospital_id]["retrieval_capacity_per_day"])
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"retrieval_{hospital_id}_{day_id}")
    for (hospital_id, day_id), idxs in transplant.items():
        cap = int(data["hospitals"][hospital_id]["transplant_capacity_per_day"])
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"transplant_{hospital_id}_{day_id}")
    for (region, day_id), idxs in lab.items():
        cap = sum(int(h["lab_capacity_per_day"]) for h in data["hospitals"].values() if h["region"] == region)
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"lab_{region}_{day_id}")
    for (hospital_id, day_id), idxs in senior_team.items():
        cap = int(data["surgical_teams"][(hospital_id, day_id)]["senior_team_capacity"])
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"senior_team_{hospital_id}_{day_id}")
    for (hospital_id, day_id), idxs in pediatric_team.items():
        cap = int(data["surgical_teams"][(hospital_id, day_id)]["pediatric_team_capacity"])
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"pediatric_team_{hospital_id}_{day_id}")
    for (donor_region, recipient_region, day_id), idxs in courier_lane.items():
        cap = int(data["courier_lanes"][(donor_region, recipient_region, day_id)]["max_shipments"])
        model.addCons(quicksum(value * x[i] for i, value in idxs) <= cap, name=f"courier_{donor_region}_{recipient_region}_{day_id}")
    for region, policy in data["regions"].items():
        model.addCons(
            quicksum(value * x[i] for i, value in region_trans.get(region, [])) >= int(policy["min_transplants"]),
            name=f"region_floor_{region}",
        )
        model.addCons(
            quicksum(value * x[i] for i, value in exports.get(region, []))
            - quicksum(value * x[i] for i, value in imports.get(region, []))
            <= int(policy["max_net_export_deficit"]),
            name=f"credit_{region}",
        )
    model.addCons(quicksum(value * x[i] for i, value in high_terms) >= int(data["config"]["min_highly_sensitized_transplants"]), name="high_floor")
    model.addCons(quicksum(value * x[i] for i, value in pediatric_terms) >= int(data["config"]["min_pediatric_transplants"]), name="pediatric_floor")
    model.setObjective(quicksum(float(candidates[i]["score"]) * x[i] for i in range(len(candidates))), "maximize")
    model.optimize()
    status = str(model.getStatus())
    selected: list[dict[str, Any]] = []
    if model.getNSols() > 0:
        selected = [candidates[i] for i in range(len(candidates)) if model.getVal(x[i]) > 0.5]
    try:
        bound = float(model.getDualbound())
    except Exception:
        bound = None
    return selected, status, bound


def write_solution(selected: list[dict[str, Any]], output: Path) -> None:
    cycles = []
    chains = []
    for index, cand in enumerate(selected, 1):
        if cand["kind"] == "cycle":
            cycles.append({"cycle_id": f"C{index:03d}", "day_id": cand["day_id"], "pair_sequence": cand["sequence"]})
        else:
            chains.append(
                {
                    "chain_id": f"CH{index:03d}",
                    "start_day_id": cand["day_id"],
                    "altruistic_donor_id": cand["altruist"],
                    "pair_sequence": cand["sequence"],
                }
            )
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"cycles": cycles, "chains": chains}, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=str(DEFAULT_ENV_DIR))
    parser.add_argument("--output", "--solution", dest="output", default="/private/tmp/robust_kidney_exchange_clearing_solution.json")
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    start = time.time()
    data = load_data(Path(args.env_dir))
    candidates = build_candidates(data)
    selected, status, bound = solve_set_packing(data, candidates, max(1.0, args.time_limit - 8.0), args.mip_gap)
    write_solution(selected, Path(args.output))
    objective = sum(float(c["score"]) for c in selected)
    summary = {
        "status": status,
        "method": "enumerated_cycle_chain_set_packing_with_scip",
        "feasible": bool(selected),
        "candidate_count": len(candidates),
        "selected_structures": len(selected),
        "selected_transplants": sum(len(c["sequence"]) for c in selected),
        "objective": objective,
        "best_bound": bound if bound is not None and math.isfinite(bound) else None,
        "time_limit_seconds": args.time_limit,
        "elapsed_seconds": time.time() - start,
        "solution_path": str(args.output),
    }
    print(json.dumps(summary, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

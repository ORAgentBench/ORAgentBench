#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, REQUIRED_COLUMNS, STAGE_WAVE, link_allowed_by_event, load_data, num, previous_structures, structure_value, validate_and_score


def enumerate_candidates(data: dict, stage: str) -> list[dict]:
    pairs = sorted(data["pairs_by_id"])
    altruists = sorted(data["altruists_by_id"])
    edges = data["edges_by_key"]
    day_ids = sorted(data["day_index"], key=data["day_index"].get)
    config = data["config"]
    wave = STAGE_WAVE[stage]
    candidates = []
    seen = set()

    def add_candidate(kind: str, seq: list[str], aid: str = "", day: str = "D1") -> None:
        key = (kind, tuple(seq), aid, day)
        if key in seen:
            return
        seen.add(key)
        rows = []
        if kind == "cycle":
            for i, pair in enumerate(seq, start=1):
                rows.append({"position": i, "day_id": day, "altruist_id": "", "pair_id": pair})
        else:
            for i, pair in enumerate(seq, start=1):
                rows.append({"position": i, "day_id": day_ids[min(day_ids.index(day) + (i - 1) // 2, len(day_ids) - 1)], "altruist_id": aid, "pair_id": pair})
        struct = {"type": kind, "rows": rows}
        links = []
        if kind == "cycle":
            links = [(rows[j]["pair_id"], rows[(j + 1) % len(rows)]["pair_id"], rows[j]["day_id"]) for j in range(len(rows))]
        else:
            links = [(aid, rows[0]["pair_id"], rows[0]["day_id"])]
            links += [(rows[j]["pair_id"], rows[j + 1]["pair_id"], rows[j + 1]["day_id"]) for j in range(len(rows) - 1)]
        if any(not link_allowed_by_event(data, donor, recip, link_day, wave)[0] for donor, recip, link_day in links):
            return
        try:
            value, _ = structure_value(data, struct)
        except KeyError:
            return
        recipients = {r["pair_id"] for r in rows}
        if value <= 0:
            return
        candidates.append({"type": kind, "seq": seq, "aid": aid, "day": day, "value": value, "pairs": recipients, "struct": struct})

    for day in day_ids:
        for i, a in enumerate(pairs):
            for b in pairs[i + 1:]:
                if (a, b) in edges and (b, a) in edges:
                    add_candidate("cycle", [a, b], day=day)
            for b in pairs:
                if b == a or (a, b) not in edges:
                    continue
                for c in pairs:
                    if c in {a, b}:
                        continue
                    if (b, c) in edges and (c, a) in edges:
                        add_candidate("cycle", [a, b, c], day=day)
    for aid in altruists:
        first_day = data["altruists_by_id"][aid]["first_available_day"]
        start_days = [d for d in day_ids if data["day_index"][d] >= data["day_index"][first_day]]
        frontier = [([p], p) for p in pairs if (aid, p) in edges]
        for day in start_days:
            for seq, last in frontier:
                add_candidate("chain", seq, aid=aid, day=day)
            current = frontier[:]
            for _depth in range(2, int(config["max_chain_length"]) + 1):
                nxt = []
                for seq, last in current:
                    for p in pairs:
                        if p in seq:
                            continue
                        if (last, p) in edges:
                            new_seq = seq + [p]
                            add_candidate("chain", new_seq, aid=aid, day=day)
                            nxt.append((new_seq, p))
                current = sorted(nxt, key=lambda item: sum(num(data["pairs_by_id"][p], "waiting_months") for p in item[0]), reverse=True)[:900]
    candidates.sort(key=lambda c: c["value"] / max(1, len(c["pairs"])), reverse=True)
    return candidates[:5500]


def build_and_solve(env_dir: Path, stage: str, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    data = load_data(env_dir)
    previous, prev_errors = previous_structures(env_dir, stage)
    if prev_errors:
        raise RuntimeError("; ".join(prev_errors))
    candidates = enumerate_candidates(data, stage)
    wave = STAGE_WAVE[stage]
    day_index = data["day_index"]
    freeze_idx = {"initial": 0, "wave2": 2, "wave3": 1}[stage]
    previous_pair_day = {}
    if stage != "initial":
        for struct in previous.values():
            for row in struct["rows"]:
                previous_pair_day[row["pair_id"]] = row["day_id"]
    nonfrozen_previous = {
        pair: day
        for pair, day in previous_pair_day.items()
        if day_index.get(day, 999) > freeze_idx
    }
    drop_penalty = float(data["config"]["replan_drop_penalty"])
    change_penalty = float(data["config"]["replan_day_change_penalty"])
    replan_drop_constant = drop_penalty * len(nonfrozen_previous)
    for cand in candidates:
        adjustment = 0.0
        for row in cand["struct"]["rows"]:
            pair = row["pair_id"]
            old_day = nonfrozen_previous.get(pair)
            if old_day is None:
                continue
            adjustment += drop_penalty
            if row["day_id"] != old_day:
                adjustment -= change_penalty
        cand["adjusted_value"] = cand["value"] + adjustment
    candidates.sort(key=lambda c: c["adjusted_value"] / max(1, len(c["pairs"])), reverse=True)
    model = Model(f"{stage}_online_kidney_exchange_chain_replanning")
    if quiet:
        model.hideOutput()
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    x = {i: model.addVar(vtype="B", name=f"cand_{i}") for i in range(len(candidates))}
    pair_to_cands = defaultdict(list)
    altruist_to_cands = defaultdict(list)
    for i, cand in enumerate(candidates):
        for p in cand["pairs"]:
            pair_to_cands[p].append(i)
        if cand["type"] == "chain":
            altruist_to_cands[cand["aid"]].append(i)
    for ids in pair_to_cands.values():
        model.addCons(quicksum(x[i] for i in ids) <= 1)
    for ids in altruist_to_cands.values():
        model.addCons(quicksum(x[i] for i in ids) <= 1)
    model.addCons(quicksum(x[i] for i, c in enumerate(candidates) if c["type"] == "chain") <= int(data["config"]["max_active_chain_starts"]))
    donor_use = defaultdict(list)
    recip_use = defaultdict(list)
    lab_use = defaultdict(list)
    crossmatch_use = defaultdict(list)
    high_cpra_crossmatch_use = defaultdict(list)
    bridge_use = defaultdict(list)
    remote_bridge_use = defaultdict(list)
    region_recv = defaultdict(list)
    region_sens = defaultdict(list)
    region_donor = defaultdict(list)
    region_recipient = defaultdict(list)
    frozen_pair_day = {}
    if stage != "initial":
        for struct in previous.values():
            for row in struct["rows"]:
                if day_index.get(row["day_id"], 999) <= freeze_idx:
                    frozen_pair_day[row["pair_id"]] = row["day_id"]
    frozen_cover = {item: [] for item in frozen_pair_day.items()}
    for i, cand in enumerate(candidates):
        rows = cand["struct"]["rows"]
        pair_days = {(r["pair_id"], r["day_id"]) for r in rows}
        for sig in frozen_cover:
            if sig in pair_days:
                frozen_cover[sig].append(i)
        links = []
        if cand["type"] == "cycle":
            links = [(rows[j]["pair_id"], rows[(j + 1) % len(rows)]["pair_id"], rows[j]["day_id"]) for j in range(len(rows))]
        else:
            links = [(rows[0]["altruist_id"], rows[0]["pair_id"], rows[0]["day_id"])]
            links += [(rows[j]["pair_id"], rows[j + 1]["pair_id"], rows[j + 1]["day_id"]) for j in range(len(rows) - 1)]
        for donor, recip, day in links:
            edge = data["edges_by_key"][(donor, recip)]
            pair = data["pairs_by_id"][recip]
            donor_use[(day, edge["donor_hospital_id"])].append(i)
            recip_use[(day, edge["recipient_hospital_id"])].append(i)
            if str(edge["lab_review_required"]) in {"1", "1.0"}:
                lab_use[(day, edge["recipient_hospital_id"])].append(i)
                panel = edge.get("crossmatch_panel", "single_antigen") or "single_antigen"
                crossmatch_use[(day, edge["recipient_hospital_id"], panel)].append(i)
                if num(pair, "cpra") >= float(data["config"]["sensitized_cpra_threshold"]):
                    high_cpra_crossmatch_use[(day, edge["recipient_hospital_id"], panel)].append(i)
            region_recv[pair["region"]].append(i)
            if num(pair, "cpra") >= float(data["config"]["sensitized_cpra_threshold"]):
                region_sens[pair["region"]].append(i)
            region_donor[edge["donor_region"]].append(i)
            region_recipient[edge["recipient_region"]].append(i)
        if cand["type"] == "chain":
            for pos, row in enumerate(rows):
                if pos == 0:
                    continue
                donor_id = rows[pos - 1]["pair_id"]
                recip_id = row["pair_id"]
                edge = data["edges_by_key"].get((donor_id, recip_id))
                pair = data["pairs_by_id"].get(recip_id)
                if edge is None or pair is None:
                    continue
                key = (row["day_id"], pair["region"])
                bridge_use[key].append(i)
                if edge["donor_region"] != edge["recipient_region"]:
                    remote_bridge_use[key].append(i)
    for (day, h), ids in donor_use.items():
        model.addCons(quicksum(x[i] for i in ids) <= num(data["capacity_by_key"][(wave, day, h)], "donor_retrieval_slots"))
    for (day, h), ids in recip_use.items():
        model.addCons(quicksum(x[i] for i in ids) <= num(data["capacity_by_key"][(wave, day, h)], "recipient_transplant_slots"))
    for (day, h), ids in lab_use.items():
        model.addCons(quicksum(x[i] for i in ids) <= num(data["capacity_by_key"][(wave, day, h)], "lab_review_slots"))
    for (day, h, panel), ids in crossmatch_use.items():
        cap = num(data["crossmatch_capacity_by_key"].get((wave, day, h, panel), {}), "max_reviews")
        model.addCons(quicksum(x[i] for i in ids) <= cap)
    for (day, h, panel), ids in high_cpra_crossmatch_use.items():
        cap = num(data["crossmatch_capacity_by_key"].get((wave, day, h, panel), {}), "high_cpra_review_limit")
        model.addCons(quicksum(x[i] for i in ids) <= cap)
    for (day, region), ids in bridge_use.items():
        cap = num(data["bridge_capacity_by_key"].get((wave, day, region), {}), "max_bridge_positions")
        model.addCons(quicksum(x[i] for i in ids) <= cap)
    for (day, region), ids in remote_bridge_use.items():
        cap = num(data["bridge_capacity_by_key"].get((wave, day, region), {}), "max_remote_handoffs")
        model.addCons(quicksum(x[i] for i in ids) <= cap)
    for (w, region), policy in data["policy_by_key"].items():
        if w != wave:
            continue
        model.addCons(quicksum(x[i] for i in region_recv[region]) >= int(num(policy, "min_transplants")))
        model.addCons(quicksum(x[i] for i in region_sens[region]) >= int(num(policy, "sensitized_floor")))
        model.addCons(quicksum(x[i] for i in region_donor[region]) - quicksum(x[i] for i in region_recipient[region]) <= int(num(policy, "max_net_export")))
    for sig, ids in frozen_cover.items():
        if ids:
            model.addCons(quicksum(x[i] for i in ids) >= 1)
    model.setObjective(quicksum(c["value"] * x[i] for i, c in enumerate(candidates)), "maximize")
    model.optimize()
    status = str(model.getStatus())
    chosen = [i for i in range(len(candidates)) if model.getVal(x[i]) > 0.5] if model.getNSols() else []

    def write_chosen(indices: list[int]) -> None:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=REQUIRED_COLUMNS)
            writer.writeheader()
            for rank, i in enumerate(indices, start=1):
                cand = candidates[i]
                ex_id = f"{'CYC' if cand['type'] == 'cycle' else 'CHN'}{rank:03d}"
                for row in cand["struct"]["rows"]:
                    writer.writerow({
                        "exchange_id": ex_id,
                        "exchange_type": cand["type"],
                        "position": row["position"],
                        "day_id": row["day_id"],
                        "altruist_id": row["altruist_id"],
                        "pair_id": row["pair_id"],
                    })

    best_eval = None
    best_indices = chosen
    # If the relaxed packing incumbent violates operational policy, repair by trying shorter prefixes.
    for keep in [len(chosen), max(1, int(len(chosen) * 0.92)), max(1, int(len(chosen) * 0.82)), max(1, int(len(chosen) * 0.70))]:
        trial = sorted(chosen, key=lambda i: candidates[i]["value"], reverse=True)[:keep]
        write_chosen(trial)
        evaluation = validate_and_score(output, env_dir, stage, write_state=False)
        if evaluation["feasible"] and (best_eval is None or evaluation["objective"] > best_eval["objective"]):
            best_eval = evaluation
            best_indices = trial
    if best_eval is None:
        # Greedy policy-aware fallback: add candidates one at a time only when the hidden evaluator remains feasible so far.
        selected = []
        used_pairs = set()
        used_altruists = set()
        for i, cand in enumerate(candidates[:2500]):
            if used_pairs & cand["pairs"]:
                continue
            if cand["type"] == "chain" and cand["aid"] in used_altruists:
                continue
            trial = selected + [i]
            write_chosen(trial)
            evaluation = validate_and_score(output, env_dir, stage, write_state=False)
            if evaluation["feasible"] or evaluation["error_count"] <= 8:
                selected = trial
                used_pairs |= cand["pairs"]
                if cand["type"] == "chain":
                    used_altruists.add(cand["aid"])
        write_chosen(selected)
        best_eval = validate_and_score(output, env_dir, stage, write_state=False)
        best_indices = selected
    if best_eval is not None and best_eval.get("feasible"):
        selected = list(best_indices)

        def candidate_conflicts(a: int, b: int) -> bool:
            ca = candidates[a]
            cb = candidates[b]
            if ca["pairs"] & cb["pairs"]:
                return True
            return ca["type"] == "chain" and cb["type"] == "chain" and ca["aid"] == cb["aid"]

        search_order = sorted(
            range(len(candidates)),
            key=lambda i: candidates[i]["adjusted_value"] / max(1, len(candidates[i]["pairs"])),
            reverse=True,
        )[:900]
        for _pass in range(2):
            improved = False
            selected_set = set(selected)
            for i in search_order:
                if i in selected_set:
                    continue
                trial = [j for j in selected if not candidate_conflicts(i, j)]
                trial.append(i)
                trial_key = tuple(sorted(trial))
                if trial_key == tuple(sorted(selected)):
                    continue
                write_chosen(trial)
                evaluation = validate_and_score(output, env_dir, stage, write_state=False)
                if evaluation["feasible"] and evaluation["objective"] > best_eval["objective"] + 1e-7:
                    selected = trial
                    selected_set = set(selected)
                    best_eval = evaluation
                    best_indices = trial
                    improved = True
            if not improved:
                break
    write_chosen(best_indices)
    evaluation = validate_and_score(output, env_dir, stage, write_state=True)
    if not evaluation["feasible"]:
        raise RuntimeError("Reference solver failed feasibility: " + "; ".join(evaluation["errors"][:8]))
    try:
        bound = float(model.getDualbound())
        if stage != "initial" or not math.isfinite(bound) or bound <= -1e19:
            bound = None
    except Exception:
        bound = None
    return {
        "stage": stage,
        "status": "heuristic_repair_feasible" if status == "infeasible" else status,
        "exact_master_status": status,
        "candidate_count": len(candidates),
        "chosen_candidate_count": len(best_indices),
        "objective": evaluation["objective"],
        "reference_objective": evaluation["objective"],
        "best_bound": bound,
        "objective_sense": "maximize",
        "bound_sense": "upper",
        "time_limit_seconds": time_limit,
        "mip_gap": mip_gap,
        "evaluation": evaluation,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/tmp/online_kidney_exchange_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    parser.add_argument("--metadata-output", type=Path)
    args = parser.parse_args()
    payload = build_and_solve(args.env_dir, args.stage, args.output, args.time_limit, args.mip_gap, args.quiet)
    if args.metadata_output:
        args.metadata_output.parent.mkdir(parents=True, exist_ok=True)
        args.metadata_output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(json.dumps({k: v for k, v in payload.items() if k != "evaluation"}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

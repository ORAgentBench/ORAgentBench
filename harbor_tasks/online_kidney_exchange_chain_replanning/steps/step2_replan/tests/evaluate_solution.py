#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "online_kidney_exchange_chain_replanning"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
REQUIRED_COLUMNS = ["exchange_id", "exchange_type", "position", "day_id", "altruist_id", "pair_id"]
STAGE_WAVE = {"initial": 1, "wave2": 2, "wave3": 3}
PREVIOUS_FILE = {"wave2": "initial_plan.csv", "wave3": "step2_replan.csv"}
OUTPUT_FILE = {"initial": "initial_plan.csv", "wave2": "step2_replan.csv", "wave3": "step3_replan.csv"}
FREEZE_DAY_INDEX = {"initial": 0, "wave2": 2, "wave3": 1}


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def num(row: dict, key: str, default: float = 0.0) -> float:
    try:
        value = float(row.get(key, default))
    except (TypeError, ValueError):
        return default
    return value if math.isfinite(value) else default


def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data_dir = env_dir / "data"
    rows = {
        "pairs": read_csv(data_dir / "patient_pairs.csv"),
        "altruists": read_csv(data_dir / "altruistic_donors.csv"),
        "edges": read_csv(data_dir / "compatibility_edges.csv"),
        "hospitals": read_csv(data_dir / "hospitals.csv"),
        "days": read_csv(data_dir / "planning_days.csv"),
        "capacity": read_csv(data_dir / "hospital_day_capacity.csv"),
        "region_policy": read_csv(data_dir / "region_policy.csv"),
        "courier_blackouts": read_csv(data_dir / "courier_blackouts.csv") if (data_dir / "courier_blackouts.csv").exists() else [],
        "crossmatch_capacity": read_csv(data_dir / "crossmatch_panel_capacity.csv") if (data_dir / "crossmatch_panel_capacity.csv").exists() else [],
        "chain_bridge_capacity": read_csv(data_dir / "chain_bridge_capacity.csv") if (data_dir / "chain_bridge_capacity.csv").exists() else [],
    }
    config = json.loads((data_dir / "config.json").read_text())
    marker = json.loads((data_dir / "current_wave.json").read_text()) if (data_dir / "current_wave.json").exists() else {"current_wave": 1, "stage": "initial"}
    return {
        **rows,
        "config": config,
        "current": marker,
        "pairs_by_id": {r["pair_id"]: r for r in rows["pairs"]},
        "altruists_by_id": {r["altruist_id"]: r for r in rows["altruists"]},
        "edges_by_key": {(r["donor_id"], r["recipient_pair_id"]): r for r in rows["edges"]},
        "hospitals_by_id": {r["hospital_id"]: r for r in rows["hospitals"]},
        "day_index": {r["day_id"]: int(num(r, "day_index")) for r in rows["days"]},
        "capacity_by_key": {(int(num(r, "wave")), r["day_id"], r["hospital_id"]): r for r in rows["capacity"]},
        "policy_by_key": {(int(num(r, "wave")), r["region"]): r for r in rows["region_policy"]},
        "blackout_keys": {(int(num(r, "wave")), r["day_id"], r["donor_hospital_id"], r["recipient_region"]) for r in rows["courier_blackouts"]},
        "crossmatch_capacity_by_key": {(int(num(r, "wave")), r["day_id"], r["recipient_hospital_id"], r["crossmatch_panel"]): r for r in rows["crossmatch_capacity"]},
        "bridge_capacity_by_key": {(int(num(r, "wave")), r["day_id"], r["region"]): r for r in rows["chain_bridge_capacity"]},
    }


def parse_solution(path: Path) -> tuple[dict[str, dict], list[str]]:
    structures: dict[str, dict] = {}
    errors: list[str] = []
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != REQUIRED_COLUMNS:
            return structures, [f"Solution columns must be exactly {REQUIRED_COLUMNS}"]
        for line_no, row in enumerate(reader, start=2):
            ex = row["exchange_id"].strip()
            typ = row["exchange_type"].strip().lower()
            day = row["day_id"].strip()
            aid = row["altruist_id"].strip()
            pair = row["pair_id"].strip()
            if not ex or not pair:
                errors.append(f"Line {line_no}: exchange_id and pair_id are required")
                continue
            if typ not in {"cycle", "chain"}:
                errors.append(f"Line {line_no}: exchange_type must be cycle or chain")
                continue
            try:
                pos = int(float(row["position"]))
            except ValueError:
                errors.append(f"Line {line_no}: position must be numeric")
                continue
            if pos <= 0:
                errors.append(f"Line {line_no}: position must be positive")
                continue
            entry = structures.setdefault(ex, {"type": typ, "rows": []})
            if entry["type"] != typ:
                errors.append(f"Line {line_no}: exchange_id {ex} mixes exchange types")
            entry["rows"].append({"position": pos, "day_id": day, "altruist_id": aid, "pair_id": pair, "line": line_no})
    for ex, struct in structures.items():
        positions = [r["position"] for r in struct["rows"]]
        if sorted(positions) != list(range(1, len(positions) + 1)):
            errors.append(f"Exchange {ex} positions must be contiguous starting at 1")
        struct["rows"].sort(key=lambda r: r["position"])
    return structures, errors


def canonical(structures: dict[str, dict]) -> set[tuple]:
    rows = set()
    for ex, struct in structures.items():
        for r in struct["rows"]:
            rows.add((struct["type"], r["position"], r["day_id"], r["altruist_id"], r["pair_id"]))
    return rows


def previous_structures(env_dir: Path, stage: str) -> tuple[dict[str, dict], list[str]]:
    if stage == "initial":
        return {}, []
    path = env_dir / "submissions" / PREVIOUS_FILE[stage]
    if not path.exists():
        return {}, [f"Missing previous plan {path}"]
    return parse_solution(path)


def link_sequence(struct: dict) -> list[tuple[str, str, str]]:
    rows = struct["rows"]
    if struct["type"] == "cycle":
        return [(rows[i]["pair_id"], rows[(i + 1) % len(rows)]["pair_id"], rows[i]["day_id"]) for i in range(len(rows))]
    aid = rows[0]["altruist_id"]
    links = [(aid, rows[0]["pair_id"], rows[0]["day_id"])]
    for i in range(len(rows) - 1):
        links.append((rows[i]["pair_id"], rows[i + 1]["pair_id"], rows[i + 1]["day_id"]))
    return links


def link_allowed_by_event(data: dict, donor: str, recip: str, day: str, wave: int) -> tuple[bool, str]:
    edge = data["edges_by_key"].get((donor, recip))
    if edge is None:
        return False, f"missing compatibility edge {donor}->{recip}"
    pair = data["pairs_by_id"][recip]
    day_idx = data["day_index"].get(day, 10**6)
    if day_idx < data["day_index"].get(pair.get("earliest_surgery_day", "D1"), 1):
        return False, f"recipient {recip} is still in workup hold on {day}"
    if donor in data["pairs_by_id"]:
        donor_pair = data["pairs_by_id"][donor]
        if day_idx < data["day_index"].get(donor_pair.get("earliest_surgery_day", "D1"), 1):
            return False, f"donor pair {donor} is still in workup hold on {day}"
    blackout = (wave, day, edge["donor_hospital_id"], edge["recipient_region"])
    if blackout in data["blackout_keys"]:
        return False, f"courier blackout blocks {donor}->{recip} on {day}"
    return True, ""


def structure_value(data: dict, struct: dict) -> tuple[float, dict[str, float]]:
    value = 0.0
    risk_penalty = 0.0
    travel_penalty = 0.0
    late_penalty = 0.0
    lab_penalty = 0.0
    bridge_penalty = 0.0
    priority_bonus = 0.0
    for donor, recip, _day in link_sequence(struct):
        edge = data["edges_by_key"][(donor, recip)]
        pair = data["pairs_by_id"][recip]
        value += num(edge, "clinical_value") * (1.0 - 0.55 * num(edge, "failure_probability"))
        risk_penalty += num(edge, "failure_probability") * 31.0
        travel_penalty += num(edge, "travel_hours") * 4.8
        late_penalty += 7.5 if str(edge["late_courier_required"]) in {"1", "1.0"} else 0.0
        lab_penalty += 5.2 if str(edge["lab_review_required"]) in {"1", "1.0"} else 0.0
        priority_bonus += 20.0 if pair["priority_tier"] == "urgent" else 8.0 if pair["priority_tier"] == "high" else 0.0
        priority_bonus += 12.0 if str(pair["pediatric"]) in {"1", "1.0"} else 0.0
    chain_start = 0.0
    if struct["type"] == "chain":
        chain_start = num(data["altruists_by_id"][struct["rows"][0]["altruist_id"]], "chain_start_value")
        for row in struct["rows"][1:]:
            bridge_penalty += num(data["pairs_by_id"].get(row["pair_id"], {}), "bridge_penalty")
    total = value + priority_bonus + chain_start - risk_penalty - travel_penalty - late_penalty - lab_penalty - bridge_penalty
    return total, {
        "clinical_value": value,
        "priority_bonus": priority_bonus,
        "chain_start_value": chain_start,
        "risk_penalty": risk_penalty,
        "travel_penalty": travel_penalty,
        "late_penalty": late_penalty,
        "lab_penalty": lab_penalty,
        "bridge_penalty": bridge_penalty,
    }


def validate_and_score(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR, stage: str = "initial", write_state: bool = True) -> dict:
    data = load_data(env_dir)
    wave = STAGE_WAVE[stage]
    structures, errors = parse_solution(solution_path)
    previous, prev_errors = previous_structures(env_dir, stage)
    errors.extend(prev_errors)
    day_index = data["day_index"]
    config = data["config"]
    used_pairs: dict[str, str] = {}
    used_altruists: dict[str, str] = {}
    donor_usage = defaultdict(int)
    recip_usage = defaultdict(int)
    lab_usage = defaultdict(float)
    crossmatch_usage = defaultdict(float)
    high_cpra_crossmatch_usage = defaultdict(float)
    bridge_usage = defaultdict(float)
    remote_bridge_usage = defaultdict(float)
    donor_region_count = defaultdict(int)
    recip_region_count = defaultdict(int)
    accepted_by_region = defaultdict(int)
    sensitized_by_region = defaultdict(int)
    transplant_count = 0
    objective = 0.0
    components = defaultdict(float)
    selected_rows = canonical(structures)
    freeze_idx = FREEZE_DAY_INDEX[stage]
    previous_pair_day = {}
    for _ex, struct in previous.items():
        for r in struct["rows"]:
            previous_pair_day[r["pair_id"]] = r["day_id"]
    current_pair_day = {}
    for _ex, struct in structures.items():
        for r in struct["rows"]:
            current_pair_day[r["pair_id"]] = r["day_id"]
    for pair_id, old_day in previous_pair_day.items():
        if day_index.get(old_day, 999) <= freeze_idx:
            if current_pair_day.get(pair_id) != old_day:
                errors.append(f"Frozen previous transplant for {pair_id} on {old_day} is missing or moved")

    for ex, struct in structures.items():
        rows = struct["rows"]
        if len(rows) > int(config["max_chain_length" if struct["type"] == "chain" else "max_cycle_length"]):
            errors.append(f"Exchange {ex} exceeds maximum length")
        if struct["type"] == "cycle" and len(rows) < 2:
            errors.append(f"Cycle {ex} must contain at least two pairs")
        if struct["type"] == "chain":
            aids = {r["altruist_id"] for r in rows}
            if len(aids) != 1 or "" in aids:
                errors.append(f"Chain {ex} must use exactly one altruist_id on every row")
            else:
                aid = next(iter(aids))
                if aid not in data["altruists_by_id"]:
                    errors.append(f"Chain {ex}: unknown altruist {aid}")
                elif used_altruists.setdefault(aid, ex) != ex:
                    errors.append(f"Altruist {aid} appears in multiple chains")
                elif day_index[rows[0]["day_id"]] < day_index[data["altruists_by_id"][aid]["first_available_day"]]:
                    errors.append(f"Chain {ex}: altruist {aid} starts before first_available_day")
        else:
            if any(r["altruist_id"] for r in rows):
                errors.append(f"Cycle {ex} must leave altruist_id blank")
            if len({r["day_id"] for r in rows}) != 1:
                errors.append(f"Cycle {ex} must keep all rows on one surgery day")
        for r in rows:
            pair_id = r["pair_id"]
            if pair_id not in data["pairs_by_id"]:
                errors.append(f"Exchange {ex}: unknown pair {pair_id}")
                continue
            if used_pairs.setdefault(pair_id, ex) != ex:
                errors.append(f"Pair {pair_id} appears in multiple exchanges")
            if r["day_id"] not in day_index:
                errors.append(f"Exchange {ex}: unknown day {r['day_id']}")
            if int(num(data["pairs_by_id"][pair_id], "reveal_wave")) > wave:
                errors.append(f"Pair {pair_id} is not visible in wave {wave}")
        if struct["type"] == "chain":
            for i, r in enumerate(rows):
                if i and day_index.get(r["day_id"], 0) < day_index.get(rows[i - 1]["day_id"], 0):
                    errors.append(f"Chain {ex} surgery days must be nondecreasing")
                if i and day_index.get(r["day_id"], 0) - day_index.get(rows[i - 1]["day_id"], 0) > 1:
                    errors.append(f"Chain {ex} has an unsupported gap between consecutive links")
        if any(r["pair_id"] not in data["pairs_by_id"] or r["day_id"] not in day_index for r in rows):
            continue
        try:
            links = link_sequence(struct)
            val, comps = structure_value(data, struct)
        except KeyError as exc:
            errors.append(f"Exchange {ex} uses missing compatibility edge {exc}")
            continue
        objective += val
        for k, v in comps.items():
            components[k] += v
        for donor, recip, day in links:
            edge = data["edges_by_key"].get((donor, recip))
            if edge is None:
                continue
            pair = data["pairs_by_id"][recip]
            donor_h = edge["donor_hospital_id"]
            recip_h = edge["recipient_hospital_id"]
            donor_usage[(day, donor_h)] += 1
            recip_usage[(day, recip_h)] += 1
            if str(edge["lab_review_required"]) in {"1", "1.0"}:
                lab_usage[(day, recip_h)] += 1
                panel = edge.get("crossmatch_panel", "single_antigen") or "single_antigen"
                crossmatch_usage[(day, recip_h, panel)] += 1
                if num(pair, "cpra") >= float(config["sensitized_cpra_threshold"]):
                    high_cpra_crossmatch_usage[(day, recip_h, panel)] += 1
            ok, reason = link_allowed_by_event(data, donor, recip, day, wave)
            if not ok:
                errors.append(f"Link {donor}->{recip} on {day} violates event rule: {reason}")
            if num(edge, "travel_hours") > num(pair, "max_courier_hours") + 1e-9:
                errors.append(f"Link {donor}->{recip} exceeds recipient courier tolerance")
            if str(edge["late_courier_required"]) in {"1", "1.0"} and str(data["hospitals_by_id"][donor_h]["late_courier_ok"]) not in {"1", "1.0"}:
                errors.append(f"Link {donor}->{recip} requires late courier from a hospital that cannot ship late")
            donor_region_count[edge["donor_region"]] += 1
            recip_region_count[edge["recipient_region"]] += 1
            accepted_by_region[pair["region"]] += 1
            if num(pair, "cpra") >= float(config["sensitized_cpra_threshold"]):
                sensitized_by_region[pair["region"]] += 1
            transplant_count += 1
        if struct["type"] == "chain":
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
                bridge_usage[key] += 1
                if edge["donor_region"] != edge["recipient_region"]:
                    remote_bridge_usage[key] += 1
    if len(used_altruists) > int(config["max_active_chain_starts"]):
        errors.append("Too many active altruistic chain starts")
    for (day, h), used in donor_usage.items():
        cap = num(data["capacity_by_key"][(wave, day, h)], "donor_retrieval_slots")
        if used > cap + 1e-9:
            errors.append(f"Donor retrieval capacity exceeded for {h}/{day}: used {used}, cap {cap}")
    for (day, h), used in recip_usage.items():
        cap = num(data["capacity_by_key"][(wave, day, h)], "recipient_transplant_slots")
        if used > cap + 1e-9:
            errors.append(f"Recipient transplant capacity exceeded for {h}/{day}: used {used}, cap {cap}")
    for (day, h), used in lab_usage.items():
        cap = num(data["capacity_by_key"][(wave, day, h)], "lab_review_slots")
        if used > cap + 1e-9:
            errors.append(f"Lab review capacity exceeded for {h}/{day}: used {used}, cap {cap}")
    for (day, h, panel), used in crossmatch_usage.items():
        cap_row = data["crossmatch_capacity_by_key"].get((wave, day, h, panel))
        if cap_row is None:
            errors.append(f"No crossmatch capacity row for wave {wave} {day}/{h}/{panel}")
            continue
        cap = num(cap_row, "max_reviews")
        if used > cap + 1e-9:
            errors.append(f"Crossmatch panel capacity exceeded for {h}/{day}/{panel}: used {used}, cap {cap}")
        high_used = high_cpra_crossmatch_usage[(day, h, panel)]
        high_cap = num(cap_row, "high_cpra_review_limit")
        if high_used > high_cap + 1e-9:
            errors.append(f"High-cPRA crossmatch capacity exceeded for {h}/{day}/{panel}: used {high_used}, cap {high_cap}")
    for (day, region), used in bridge_usage.items():
        cap_row = data["bridge_capacity_by_key"].get((wave, day, region))
        if cap_row is None:
            errors.append(f"No chain bridge capacity row for wave {wave} {day}/{region}")
            continue
        cap = num(cap_row, "max_bridge_positions")
        if used > cap + 1e-9:
            errors.append(f"Chain bridge coordination capacity exceeded for {region}/{day}: used {used}, cap {cap}")
        remote_used = remote_bridge_usage[(day, region)]
        remote_cap = num(cap_row, "max_remote_handoffs")
        if remote_used > remote_cap + 1e-9:
            errors.append(f"Remote chain handoff capacity exceeded for {region}/{day}: used {remote_used}, cap {remote_cap}")
    for (w, region), policy in data["policy_by_key"].items():
        if w != wave:
            continue
        if accepted_by_region[region] < int(num(policy, "min_transplants")):
            errors.append(f"Region {region} below wave {wave} transplant floor")
        if sensitized_by_region[region] < int(num(policy, "sensitized_floor")):
            errors.append(f"Region {region} below sensitized-patient floor")
        net_export = donor_region_count[region] - recip_region_count[region]
        if net_export > int(num(policy, "max_net_export")):
            errors.append(f"Region {region} exceeds net donor export limit")
    if stage != "initial":
        for pair, old_day in previous_pair_day.items():
            if pair in used_pairs:
                new_day = next(r["day_id"] for s in structures.values() for r in s["rows"] if r["pair_id"] == pair)
                if day_index.get(old_day, 99) > freeze_idx and new_day != old_day:
                    objective -= float(config["replan_day_change_penalty"])
                    components["replan_day_change_penalty"] += float(config["replan_day_change_penalty"])
            elif day_index.get(old_day, 99) > freeze_idx:
                objective -= float(config["replan_drop_penalty"])
                components["replan_drop_penalty"] += float(config["replan_drop_penalty"])
    feasible = not errors
    if write_state and feasible:
        state = {
            "stage": stage,
            "wave": wave,
            "transplant_count": transplant_count,
            "objective": objective,
            "selected_rows": sorted([list(row) for row in selected_rows]),
        }
        state_dir = env_dir / "state"
        state_dir.mkdir(parents=True, exist_ok=True)
        (state_dir / f"wave{wave}_accepted_state.json").write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    return {
        "feasible": feasible,
        "errors": errors,
        "error_count": len(errors),
        "objective": objective,
        "profit": objective,
        "objective_sense": "maximize",
        "wave": wave,
        "structure_count": len(structures),
        "cycle_count": sum(1 for s in structures.values() if s["type"] == "cycle"),
        "chain_count": sum(1 for s in structures.values() if s["type"] == "chain"),
        "transplant_count": transplant_count,
        "components": dict(components),
        "crossmatch_usage": {f"{day}|{h}|{panel}": value for (day, h, panel), value in sorted(crossmatch_usage.items())},
        "bridge_usage": {f"{day}|{region}": value for (day, region), value in sorted(bridge_usage.items())},
        "accepted_by_region": dict(accepted_by_region),
        "sensitized_by_region": dict(sensitized_by_region),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", type=Path, required=True)
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--stage", choices=sorted(STAGE_WAVE), default="initial")
    parser.add_argument("--no-write-state", action="store_true")
    args = parser.parse_args()
    payload = validate_and_score(args.solution, args.env_dir, args.stage, write_state=not args.no_write_state)
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["feasible"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

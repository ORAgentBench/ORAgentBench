#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json, math
from collections import defaultdict
from pathlib import Path

ENV_NAME = "carbon_aware_compute_scheduling"
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    REPO_ROOT = _THIS_FILE.parents[3]
    DEFAULT_ENV_DIR = REPO_ROOT / "agent_envs" / ENV_NAME
else:
    REPO_ROOT = Path("/")
    DEFAULT_ENV_DIR = Path("/app")
COLUMNS = ["workload_id", "region_id", "start_slot"]

def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))

def load_data(env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = env_dir / "data"
    return {
        "config": json.loads((data / "config.json").read_text()),
        "regions": {r["region_id"]: r for r in read_csv(data / "regions.csv")},
        "slots": {r["slot_id"]: int(r["hour_index"]) for r in read_csv(data / "time_slots.csv")},
        "slot_ids": [r["slot_id"] for r in read_csv(data / "time_slots.csv")],
        "workloads": {r["workload_id"]: r for r in read_csv(data / "workloads.csv")},
        "capacity": {(r["region_id"], r["slot_id"]): float(r["compute_capacity_kw"]) - float(r["maintenance_reserved_kw"]) for r in read_csv(data / "region_slot_capacity.csv")},
        "environment": {(r["region_id"], r["slot_id"]): r for r in read_csv(data / "region_slot_environment.csv")},
        "eligibility": {(r["workload_id"], r["region_id"]): r for r in read_csv(data / "workload_region_eligibility.csv")},
    }

def occupied_slots(start: str, duration: int, slot_ids: list[str]) -> list[str]:
    idx = slot_ids.index(start)
    return slot_ids[idx: idx + duration]

def evaluate(solution_path: Path, env_dir: Path = DEFAULT_ENV_DIR) -> dict:
    data = load_data(env_dir)
    errors: list[str] = []
    assignments = {}
    try:
        with solution_path.open(newline="", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                return {"environment": ENV_NAME, "feasible": False, "errors": [f"Solution columns must be exactly {COLUMNS}"], "error_count": 1}
            for line_no, row in enumerate(reader, start=2):
                w = row["workload_id"].strip(); r = row["region_id"].strip(); s = row["start_slot"].strip()
                if w in assignments:
                    errors.append(f"Line {line_no}: duplicate workload {w}")
                    continue
                assignments[w] = (r, s)
    except FileNotFoundError:
        errors.append("Solution file not found.")

    workloads = data["workloads"]; slot_ids = data["slot_ids"]; slots = data["slots"]; tol = float(data["config"]["feasibility_tolerance"])
    for w in workloads:
        if w not in assignments:
            errors.append(f"Missing assignment for {w}")
    active = defaultdict(float)
    objective = 0.0
    emissions = 0.0
    energy_cost = 0.0
    latency_cost = 0.0
    deferral_cost = 0.0
    transfer_cost = 0.0
    flexible_energy = 0.0
    flexible_green_energy = 0.0

    for w, (r, s) in assignments.items():
        if w not in workloads:
            errors.append(f"Unknown workload {w}")
            continue
        row = workloads[w]
        if r not in data["regions"]:
            errors.append(f"Unknown region {r} for {w}")
            continue
        if s not in slots:
            errors.append(f"Unknown start slot {s} for {w}")
            continue
        if (w, r) not in data["eligibility"]:
            errors.append(f"Region {r} is not eligible for {w}")
            continue
        duration = int(row["duration_slots"]); power = float(row["power_kw"])
        earliest = slots[row["earliest_slot"]]; deadline = slots[row["deadline_slot"]]
        start_idx = slots[s]; end_idx = start_idx + duration - 1
        if start_idx < earliest:
            errors.append(f"{w} starts before earliest slot")
        if end_idx > deadline or end_idx >= len(slot_ids):
            errors.append(f"{w} finishes after its deadline")
            continue
        elig = data["eligibility"][(w, r)]
        if float(elig["latency_ms"]) > float(row["max_latency_ms"]) + tol:
            errors.append(f"{w} exceeds latency limit in {r}")
        for os in occupied_slots(s, duration, slot_ids):
            active[(r, os)] += power
            env = data["environment"][(r, os)]
            carbon_term = power * float(env["carbon_kg_per_kwh"])
            price_term = power * float(env["energy_price_per_kwh"])
            emissions += carbon_term
            energy_cost += price_term
            if int(row["flexible_for_green_shift"]):
                flexible_energy += power
                flexible_green_energy += power * float(env["green_score"])
        priority = float(row["priority_weight"])
        latency_cost += priority * float(data["config"]["latency_penalty_per_ms_priority"]) * float(elig["latency_ms"])
        deferral_cost += priority * float(data["config"]["deferral_penalty_per_slot_priority"]) * max(0, start_idx - earliest)
        transfer_cost += float(elig["data_transfer_cost"])

    for key, used in active.items():
        cap = data["capacity"].get(key)
        if cap is None:
            errors.append(f"No capacity row for {key}")
        elif used > cap + tol:
            errors.append(f"Capacity exceeded at {key[0]},{key[1]}: {used:.3f} > {cap:.3f}")
    green_share = flexible_green_energy / flexible_energy if flexible_energy > tol else 1.0
    if green_share + tol < float(data["config"]["flexible_green_energy_min_share"]):
        errors.append(f"Flexible workload green share {green_share:.4f} is below target")
    objective = (
        energy_cost
        + float(data["config"]["carbon_price_per_kg"]) * emissions
        + latency_cost
        + deferral_cost
        + transfer_cost
    )
    return {
        "environment": ENV_NAME,
        "feasible": len(errors) == 0,
        "objective": objective,
        "total_cost": objective,
        "emissions_kg": emissions,
        "green_share": green_share,
        "cost_components": {
            "energy_cost": energy_cost,
            "carbon_cost": float(data["config"]["carbon_price_per_kg"]) * emissions,
            "latency_cost": latency_cost,
            "deferral_cost": deferral_cost,
            "transfer_cost": transfer_cost,
        },
        "errors": errors[:200],
        "error_count": len(errors),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--solution", required=True, type=Path)
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    args = parser.parse_args()
    print(json.dumps(evaluate(args.solution, args.env_dir), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data, occupied_slots

def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    slot_ids = data["slot_ids"]; slots = data["slots"]; cfg = data["config"]
    model = Model("carbon_aware_compute_scheduling")
    x = {}
    for w, row in data["workloads"].items():
        duration = int(row["duration_slots"])
        earliest = slots[row["earliest_slot"]]; deadline = slots[row["deadline_slot"]]
        for (ww, r), elig in data["eligibility"].items():
            if ww != w:
                continue
            for s in slot_ids:
                start = slots[s]; end = start + duration - 1
                if start >= earliest and end <= deadline and end < len(slot_ids):
                    x[w, r, s] = model.addVar(vtype="B", name=f"x[{w},{r},{s}]")
    for w in data["workloads"]:
        model.addCons(quicksum(var for (ww, _, _), var in x.items() if ww == w) == 1, name=f"assign[{w}]")
    for r in data["regions"]:
        for slot in slot_ids:
            model.addCons(
                quicksum(float(data["workloads"][w]["power_kw"]) * var for (w, rr, s), var in x.items() if rr == r and slot in occupied_slots(s, int(data["workloads"][w]["duration_slots"]), slot_ids))
                <= data["capacity"][(r, slot)],
                name=f"capacity[{r},{slot}]",
            )
    flex_energy = []
    flex_green = []
    for (w, r, s), var in x.items():
        row = data["workloads"][w]
        if int(row["flexible_for_green_shift"]):
            for slot in occupied_slots(s, int(row["duration_slots"]), slot_ids):
                power = float(row["power_kw"])
                flex_energy.append(power * var)
                flex_green.append(power * float(data["environment"][(r, slot)]["green_score"]) * var)
    if flex_energy:
        model.addCons(quicksum(flex_green) >= float(cfg["flexible_green_energy_min_share"]) * quicksum(flex_energy), name="green_share")
    terms = []
    for (w, r, s), var in x.items():
        row = data["workloads"][w]; elig = data["eligibility"][(w, r)]
        power = float(row["power_kw"]); priority = float(row["priority_weight"])
        slot_cost = 0.0
        for slot in occupied_slots(s, int(row["duration_slots"]), slot_ids):
            env = data["environment"][(r, slot)]
            slot_cost += power * float(env["energy_price_per_kwh"])
            slot_cost += float(cfg["carbon_price_per_kg"]) * power * float(env["carbon_kg_per_kwh"])
        slot_cost += priority * float(cfg["latency_penalty_per_ms_priority"]) * float(elig["latency_ms"])
        slot_cost += priority * float(cfg["deferral_penalty_per_slot_priority"]) * max(0, slots[s] - slots[row["earliest_slot"]])
        slot_cost += float(elig["data_transfer_cost"])
        terms.append(slot_cost * var)
    model.setObjective(quicksum(terms), "minimize")
    return model, x, data

def write_solution(path: Path, model: Model, x: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["workload_id", "region_id", "start_slot"])
        writer.writeheader()
        for (w, r, s), var in sorted(x.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"workload_id": w, "region_id": r, "start_slot": s})

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/carbon_aware_compute_scheduling_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, x, data = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, x)
    ev = evaluate(args.output, args.env_dir)
    if not ev["feasible"]:
        raise RuntimeError(json.dumps(ev, indent=2, sort_keys=True))
    print(json.dumps({"status": str(model.getStatus()), "objective": model.getObjVal(), "best_bound": model.getDualbound(), "mip_gap": model.getGap(), "solution": str(args.output), "evaluation_objective": ev["objective"]}, indent=2, sort_keys=True))
if __name__ == "__main__":
    main()

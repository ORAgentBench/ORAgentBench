#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, MODES, evaluate, load_data, mode_allowed

def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir); cfg = data["config"]
    model = Model("hybrid_telehealth_appointment_scheduling")
    x = {}
    for p, patient in data["patients"].items():
        for provider_id, provider in data["providers"].items():
            if provider["specialty"] != patient["specialty_needed"]:
                continue
            for slot_id, slot in data["slots"].items():
                idx = data["slot_index"][slot_id]
                if idx < data["slot_index"][patient["earliest_slot"]] or idx > data["slot_index"][patient["due_slot"]]:
                    continue
                if data["availability"].get((provider_id, slot_id), 0) != 1:
                    continue
                for mode in MODES:
                    if mode_allowed(patient, data["types"][patient["appointment_type"]], provider, mode):
                        if int(patient["continuity_required"]) and provider_id != patient["preferred_provider"]:
                            continue
                        x[p, provider_id, slot_id, mode] = model.addVar(vtype="B", name=f"x[{p},{provider_id},{slot_id},{mode}]")
    for p in data["patients"]:
        model.addCons(quicksum(var for (pp, _, _, _), var in x.items() if pp == p) == 1, name=f"assign[{p}]")
    for provider_id in data["providers"]:
        for slot_id in data["slots"]:
            model.addCons(quicksum(var for (_, pr, sl, _), var in x.items() if pr == provider_id and sl == slot_id) <= 1, name=f"provider_slot[{provider_id},{slot_id}]")
        for day in {slot["day"] for slot in data["slots"].values()}:
            model.addCons(quicksum(var for (_, pr, sl, _), var in x.items() if pr == provider_id and data["slots"][sl]["day"] == day) <= int(data["providers"][provider_id]["daily_slot_limit"]), name=f"provider_day[{provider_id},{day}]")
    for slot_id, slot in data["slots"].items():
        model.addCons(quicksum(var for (_, _, sl, mode), var in x.items() if sl == slot_id and mode == "in_person") <= int(slot["in_person_room_capacity"]), name=f"rooms[{slot_id}]")
        model.addCons(quicksum(var for (_, _, sl, mode), var in x.items() if sl == slot_id and mode == "telehealth") <= int(slot["telehealth_channel_capacity"]), name=f"tele[{slot_id}]")
        model.addCons(quicksum(var for (p, _, sl, _), var in x.items() if sl == slot_id and int(data["types"][data["patients"][p]["appointment_type"]]["requires_exam_room"])) <= int(slot["exam_room_capacity"]), name=f"exam[{slot_id}]")
    terms = []
    for (p, provider_id, slot_id, mode), var in x.items():
        patient = data["patients"][p]
        wait = data["slot_index"][slot_id] - data["slot_index"][patient["earliest_slot"]]
        cost = float(cfg["wait_penalty_per_slot_priority"]) * float(patient["priority_weight"]) * max(0, wait)
        if patient["preferred_provider"] and provider_id != patient["preferred_provider"]:
            cost += float(cfg["nonpreferred_provider_penalty"])
        cost += float(cfg["telehealth_mode_penalty"] if mode == "telehealth" else cfg["in_person_mode_penalty"])
        terms.append(cost * var)
    model.setObjective(quicksum(terms), "minimize")
    return model, x, data

def write_solution(path: Path, model: Model, x: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["patient_id", "provider_id", "slot_id", "mode"])
        writer.writeheader()
        for (p, provider, slot, mode), var in sorted(x.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"patient_id": p, "provider_id": provider, "slot_id": slot, "mode": mode})

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/hybrid_telehealth_appointment_scheduling_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, x, data = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit); model.setParam("limits/gap", args.mip_gap)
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

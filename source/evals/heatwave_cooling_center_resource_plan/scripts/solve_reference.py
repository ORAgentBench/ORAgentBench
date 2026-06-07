#!/usr/bin/env python3
from __future__ import annotations
import argparse, csv, json
from pathlib import Path
from pyscipopt import Model, quicksum
from evaluate_solution import DEFAULT_ENV_DIR, evaluate, load_data

def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir); cfg = data["config"]
    model = Model("heatwave_cooling_center_resource_plan")
    open_var = {c: model.addVar(vtype="B", name=f"open[{c}]") for c in data["centers"]}
    assign = {(n, c): model.addVar(lb=0.0, name=f"assign[{n},{c}]") for (n, c) in data["coverage"]}
    res = {(c, r): model.addVar(vtype="I", lb=0.0, name=f"res[{c},{r}]") for c in data["centers"] for r in data["resources"]}
    for n, row in data["neighborhoods"].items():
        demand = float(row["heat_vulnerable_people"])
        model.addCons(quicksum(assign[nn, c] for (nn, c) in assign if nn == n) >= demand * float(row["min_service_rate"]), name=f"min_service[{n}]")
        model.addCons(quicksum(assign[nn, c] for (nn, c) in assign if nn == n) <= demand, name=f"demand[{n}]")
    for (n, c), var in assign.items():
        model.addCons(var <= float(data["neighborhoods"][n]["heat_vulnerable_people"]) * open_var[c], name=f"open_link[{n},{c}]")
    for c, row in data["centers"].items():
        served = quicksum(var for (n, cc), var in assign.items() if cc == c)
        model.addCons(
            served <= float(row["base_capacity_people"]) * open_var[c]
            + float(data["resources"]["cooling_bus"]["people_per_unit"]) * res[c, "cooling_bus"],
            name=f"center_cap[{c}]",
        )
        model.addCons(served <= float(data["resources"]["staff_team"]["people_per_unit"]) * res[c, "staff_team"], name=f"staff_cap[{c}]")
        model.addCons(served <= float(data["resources"]["water_pallet"]["people_per_unit"]) * res[c, "water_pallet"], name=f"water_cap[{c}]")
        high = quicksum(var * float(data["neighborhoods"][n]["high_risk_share"]) for (n, cc), var in assign.items() if cc == c)
        model.addCons(high <= float(data["resources"]["medical_kit"]["people_per_unit"]) * res[c, "medical_kit"], name=f"medical_cap[{c}]")
        for r, rr in data["resources"].items():
            model.addCons(res[c, r] <= data["limits"][(c, r)] * open_var[c], name=f"limit[{c},{r}]")
            model.addCons(res[c, r] >= float(rr["min_units_if_open"]) * open_var[c], name=f"min_res[{c},{r}]")
    for r, rr in data["resources"].items():
        model.addCons(quicksum(res[c, r] for c in data["centers"]) <= float(rr["total_available"]), name=f"budget[{r}]")
    terms = []
    for c, row in data["centers"].items():
        terms.append(float(row["open_cost"]) * open_var[c])
    for (n, c), var in assign.items():
        terms.append(float(data["coverage"][(n, c)]["assignment_cost_per_person"]) * var)
    for c in data["centers"]:
        for r, rr in data["resources"].items():
            terms.append(float(rr["unit_cost"]) * res[c, r])
    for n, row in data["neighborhoods"].items():
        demand = float(row["heat_vulnerable_people"])
        served = quicksum(assign[nn, c] for (nn, c) in assign if nn == n)
        terms.append(float(cfg["unserved_penalty_per_person"]) * (demand - served))
    model.setObjective(quicksum(terms), "minimize")
    return model, open_var, assign, res, data

def write_solution(path: Path, model: Model, open_var: dict, assign: dict, res: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "neighborhood_id", "center_id", "resource_id", "value"])
        writer.writeheader()
        for c, var in sorted(open_var.items()):
            if model.getVal(var) > 0.5:
                writer.writerow({"row_type": "open", "neighborhood_id": "", "center_id": c, "resource_id": "", "value": "1"})
        for (n, c), var in sorted(assign.items()):
            val = model.getVal(var)
            if val > 1e-7:
                writer.writerow({"row_type": "assignment", "neighborhood_id": n, "center_id": c, "resource_id": "", "value": f"{val:.10f}"})
        for (c, r), var in sorted(res.items()):
            val = round(model.getVal(var))
            if val > 0:
                writer.writerow({"row_type": "resource", "neighborhood_id": "", "center_id": c, "resource_id": r, "value": str(val)})

def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/heatwave_cooling_center_resource_plan_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()
    model, open_var, assign, res, data = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit); model.setParam("limits/gap", args.mip_gap)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")
    write_solution(args.output, model, open_var, assign, res)
    ev = evaluate(args.output, args.env_dir)
    if not ev["feasible"]:
        raise RuntimeError(json.dumps(ev, indent=2, sort_keys=True))
    print(json.dumps({"status": str(model.getStatus()), "objective": model.getObjVal(), "best_bound": model.getDualbound(), "mip_gap": model.getGap(), "solution": str(args.output), "evaluation_objective": ev["objective"]}, indent=2, sort_keys=True))
if __name__ == "__main__":
    main()

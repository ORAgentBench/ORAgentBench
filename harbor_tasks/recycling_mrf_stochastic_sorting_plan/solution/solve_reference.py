#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

from pyscipopt import Model, quicksum

from evaluate_solution import DEFAULT_ENV_DIR, SHARE_COLUMNS, eligible, evaluate, load_data, qc_required


def build_model(env_dir: Path = DEFAULT_ENV_DIR):
    data = load_data(env_dir)
    increment = float(data["config"]["ton_increment"])
    model = Model("recycling_mrf_stochastic_sorting_plan")

    open_line = {line_id: model.addVar(vtype="B", name=f"open[{line_id}]") for line_id in data["lines"]}
    labor_hours = {
        line_id: model.addVar(lb=0.0, ub=float(row["max_labor_hours"]), name=f"labor[{line_id}]")
        for line_id, row in data["lines"].items()
    }
    qc_tests = {
        line_id: model.addVar(vtype="I", lb=0, ub=int(float(row["max_qc_tests"])), name=f"qc[{line_id}]")
        for line_id, row in data["lines"].items()
    }

    process = {}
    qc_gate = {}
    for scenario_id in data["scenarios"]:
        for batch_id, batch in data["batches"].items():
            available = float(data["quality"][scenario_id, batch_id]["available_tons"])
            ub_units = int(round(available / increment))
            for line_id, line in data["lines"].items():
                if eligible(line, batch):
                    process[scenario_id, batch_id, line_id] = model.addVar(
                        vtype="I",
                        lb=0,
                        ub=ub_units,
                        name=f"x[{scenario_id},{batch_id},{line_id}]",
                    )
                    if qc_required(batch) > 0:
                        qc_gate[scenario_id, batch_id, line_id] = model.addVar(
                            vtype="B",
                            name=f"qcgate[{scenario_id},{batch_id},{line_id}]",
                        )
    sell = {
        (scenario_id, commodity_id): model.addVar(lb=0.0, name=f"sell[{scenario_id},{commodity_id}]")
        for scenario_id in data["scenarios"]
        for commodity_id in data["commodities"]
    }
    shortfall = {
        (scenario_id, commodity_id): model.addVar(lb=0.0, name=f"shortfall[{scenario_id},{commodity_id}]")
        for scenario_id in data["scenarios"]
        for commodity_id in data["commodities"]
    }
    worst_priority_shortfall = model.addVar(lb=0.0, name="worst_priority_shortfall")

    model.addCons(quicksum(labor_hours.values()) <= float(data["config"]["total_labor_hours_budget"]), name="total_labor")
    model.addCons(quicksum(qc_tests.values()) <= float(data["config"]["total_qc_tests"]), name="total_qc")
    model.addCons(
        quicksum(open_line[lid] for lid, row in data["lines"].items() if row["family"] == "fiber")
        >= float(data["config"]["required_open_fiber_lines"]),
        name="open_fiber",
    )
    model.addCons(
        quicksum(open_line[lid] for lid, row in data["lines"].items() if row["family"] == "plastic")
        >= float(data["config"]["required_open_plastic_lines"]),
        name="open_plastic",
    )
    model.addCons(
        quicksum(open_line[lid] for lid, row in data["lines"].items() if row["family"] in {"metal", "glass_metal", "mixed"})
        >= float(data["config"]["required_open_container_lines"]),
        name="open_container",
    )

    for line_id, line in data["lines"].items():
        model.addCons(labor_hours[line_id] <= float(line["max_labor_hours"]) * open_line[line_id], name=f"labor_max[{line_id}]")
        model.addCons(labor_hours[line_id] >= float(line["min_labor_hours"]) * open_line[line_id], name=f"labor_min[{line_id}]")
        model.addCons(qc_tests[line_id] <= int(float(line["max_qc_tests"])) * open_line[line_id], name=f"qc_max[{line_id}]")
        model.addCons(qc_tests[line_id] >= int(float(line["min_qc_tests"])) * open_line[line_id], name=f"qc_min[{line_id}]")

    expected_margin = 0
    for scenario_id, scenario in data["scenarios"].items():
        labor_multiplier = float(scenario["labor_multiplier"])
        recovery_multiplier = float(scenario["recovery_multiplier"])
        demand_multiplier = float(scenario["demand_multiplier"])
        scenario_terms = []
        priority_shortfall_terms = []

        for batch_id, batch in data["batches"].items():
            available = float(data["quality"][scenario_id, batch_id]["available_tons"])
            processed = quicksum(
                increment * var
                for (s, b, _), var in process.items()
                if s == scenario_id and b == batch_id
            )
            model.addCons(processed <= available, name=f"available[{scenario_id},{batch_id}]")
            floor = float(batch["must_process_rate"]) * available
            if floor > 0:
                model.addCons(processed >= floor, name=f"priority_floor[{scenario_id},{batch_id}]")
            penalty = (
                float(data["config"]["unprocessed_priority_penalty_per_ton"])
                if batch["municipal_priority"] == "1"
                else float(data["config"]["unprocessed_regular_penalty_per_ton"])
            )
            scenario_terms.append(-(available - processed) * penalty)

        recovered_by_commodity = {commodity_id: 0 for commodity_id in data["commodities"]}
        for line_id, line in data["lines"].items():
            line_processed = quicksum(
                increment * var
                for (s, _, l), var in process.items()
                if s == scenario_id and l == line_id
            )
            model.addCons(
                line_processed <= float(line["capacity_tons"]) * float(scenario["volume_multiplier"]) * open_line[line_id],
                name=f"capacity[{scenario_id},{line_id}]",
            )
            model.addCons(
                line_processed >= float(line["min_open_tons"]) * open_line[line_id],
                name=f"min_open_tons[{scenario_id},{line_id}]",
            )
            line_labor = float(line["base_labor_hours"]) * open_line[line_id] + quicksum(
                increment * var * float(line["labor_hours_per_ton"]) * labor_multiplier
                for (s, _, l), var in process.items()
                if s == scenario_id and l == line_id
            )
            model.addCons(line_labor <= labor_hours[line_id], name=f"labor_use[{scenario_id},{line_id}]")
            scenario_terms.append(
                -quicksum(
                    increment * var * float(line["variable_cost_per_ton"])
                    for (s, _, l), var in process.items()
                    if s == scenario_id and l == line_id
                )
            )

        for (scenario_key, batch_id, line_id), var in process.items():
            if scenario_key != scenario_id:
                continue
            batch = data["batches"][batch_id]
            line = data["lines"][line_id]
            available = float(data["quality"][scenario_id, batch_id]["available_tons"])
            model.addCons(increment * var <= available * open_line[line_id], name=f"open_link[{scenario_id},{batch_id},{line_id}]")
            req = qc_required(batch)
            if req > 0:
                gate = qc_gate[scenario_id, batch_id, line_id]
                model.addCons(increment * var <= available * gate, name=f"qc_gate_volume[{scenario_id},{batch_id},{line_id}]")
                model.addCons(qc_tests[line_id] >= req * gate, name=f"qc_gate_tests[{scenario_id},{batch_id},{line_id}]")
            clean_from_row = 0
            for commodity_id, share_col in SHARE_COLUMNS.items():
                clean = (
                    increment
                    * var
                    * float(data["quality"][scenario_id, batch_id][share_col])
                    * data["recovery"][line_id, commodity_id]
                    * recovery_multiplier
                )
                recovered_by_commodity[commodity_id] += clean
                clean_from_row += clean
            scenario_terms.append(-(increment * var - clean_from_row) * float(data["config"]["residue_disposal_cost_per_ton"]))

        for commodity_id, commodity in data["commodities"].items():
            cap = float(commodity["contract_max_tons"]) * demand_multiplier
            floor = float(commodity["contract_floor_tons"]) * demand_multiplier
            model.addCons(sell[scenario_id, commodity_id] <= recovered_by_commodity[commodity_id], name=f"recovered[{scenario_id},{commodity_id}]")
            model.addCons(sell[scenario_id, commodity_id] <= cap, name=f"contract_cap[{scenario_id},{commodity_id}]")
            model.addCons(shortfall[scenario_id, commodity_id] >= floor - sell[scenario_id, commodity_id], name=f"shortfall[{scenario_id},{commodity_id}]")
            scenario_terms.append(sell[scenario_id, commodity_id] * float(commodity["price_per_ton"]))
            scenario_terms.append(-shortfall[scenario_id, commodity_id] * float(commodity["shortfall_penalty_per_ton"]))
            if commodity["priority_contract"] == "1":
                priority_shortfall_terms.append(shortfall[scenario_id, commodity_id])
        model.addCons(worst_priority_shortfall >= quicksum(priority_shortfall_terms), name=f"tail[{scenario_id}]")
        expected_margin += float(scenario["probability"]) * quicksum(scenario_terms)

    first_stage_cost = (
        quicksum(open_line[line_id] * float(row["fixed_cost"]) for line_id, row in data["lines"].items())
        + quicksum(labor_hours.values()) * float(data["config"]["labor_cost_per_hour"])
        + quicksum(qc_tests.values()) * float(data["config"]["qc_test_cost"])
    )
    objective = expected_margin - first_stage_cost - worst_priority_shortfall * float(data["config"]["tail_contract_shortfall_penalty"])
    model.setObjective(objective, "maximize")
    return model, data, open_line, labor_hours, qc_tests, process, sell


def write_solution(path: Path, model: Model, data: dict, open_line: dict, labor_hours: dict, qc_tests: dict, process: dict, sell: dict) -> None:
    increment = float(data["config"]["ton_increment"])
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["row_type", "line_id", "scenario_id", "batch_id", "commodity_id", "value"])
        writer.writeheader()
        for line_id in sorted(data["lines"]):
            writer.writerow({"row_type": "open_line", "line_id": line_id, "scenario_id": "", "batch_id": "", "commodity_id": "", "value": int(round(model.getVal(open_line[line_id])))})
        for line_id in sorted(data["lines"]):
            writer.writerow({"row_type": "labor_hours", "line_id": line_id, "scenario_id": "", "batch_id": "", "commodity_id": "", "value": f"{model.getVal(labor_hours[line_id]):.8f}"})
        for line_id in sorted(data["lines"]):
            writer.writerow({"row_type": "qc_tests", "line_id": line_id, "scenario_id": "", "batch_id": "", "commodity_id": "", "value": int(round(model.getVal(qc_tests[line_id])))})
        for (scenario_id, batch_id, line_id), var in sorted(process.items()):
            tons = round(model.getVal(var)) * increment
            if tons > 1e-7:
                writer.writerow({"row_type": "process", "line_id": line_id, "scenario_id": scenario_id, "batch_id": batch_id, "commodity_id": "", "value": f"{tons:.1f}"})
        for (scenario_id, commodity_id), var in sorted(sell.items()):
            value = model.getVal(var)
            if value > 1e-7:
                writer.writerow({"row_type": "sell", "line_id": "", "scenario_id": scenario_id, "batch_id": "", "commodity_id": commodity_id, "value": f"{value:.8f}"})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-dir", default=DEFAULT_ENV_DIR, type=Path)
    parser.add_argument("--output", default=Path("/private/tmp/recycling_mrf_stochastic_sorting_plan_solution.csv"), type=Path)
    parser.add_argument("--time-limit", default=300.0, type=float)
    parser.add_argument("--mip-gap", default=0.0005, type=float)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    model, data, open_line, labor_hours, qc_tests, process, sell = build_model(args.env_dir)
    model.setParam("limits/time", args.time_limit)
    model.setParam("limits/gap", args.mip_gap)
    model.setParam("presolving/maxrounds", 5)
    if args.quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()
    if model.getNSols() == 0:
        raise RuntimeError(f"No solution found; status={model.getStatus()}")

    write_solution(args.output, model, data, open_line, labor_hours, qc_tests, process, sell)
    evaluation = evaluate(args.output, args.env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(json.dumps(evaluation, indent=2, sort_keys=True))
    print(json.dumps({
        "status": str(model.getStatus()),
        "objective": model.getObjVal(),
        "best_bound": model.getDualbound(),
        "mip_gap": model.getGap(),
        "solution": str(args.output),
        "evaluation_objective": evaluation["objective"],
        "open_lines": evaluation["open_lines"],
        "total_labor_hours": evaluation["total_labor_hours"],
        "total_qc_tests": evaluation["total_qc_tests"],
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 5:
    sys.path.insert(0, str(_THIS_FILE.parents[5]))

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    compute_components,
    coverage_skills,
    coverage,
    derived_requirement,
    evaluate,
    f,
    handoff_coverage,
    load_data,
    role_contribution,
    template_covers,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    model = Model("IndustryOR_26_harbormart_staffing_templates")

    x = {}
    for day in data["days"]:
        day_type = data["calendar"][day]["day_type"]
        for template in data["templates"]:
            cap = f(data["availability"][(day_type, template)], "max_staff_count")
            allowed = int(float(data["availability"][(day_type, template)]["allowed"])) == 1
            for pool in data["labor_pools"]:
                elig = data["pool_template_eligibility"][(pool, template)]
                pool_allowed = int(float(elig["allowed"])) == 1
                ub = min(cap, f(elig, "max_staff_count")) if allowed and pool_allowed else 0.0
                x[day, template, pool] = model.addVar(lb=0.0, ub=ub, vtype="I", name=f"assign[{day},{template},{pool}]")

    for day in data["days"]:
        day_type = data["calendar"][day]["day_type"]
        for template in data["templates"]:
            cap = f(data["availability"][(day_type, template)], "max_staff_count")
            model.addCons(
                quicksum(x[day, template, pool] for pool in data["labor_pools"]) <= cap,
                name=f"template_pool_sum_cap[{day},{template}]",
            )

    model.setObjective(
        quicksum(
            f(data["templates"][template], "cost_per_staff") * f(data["labor_pools"][pool], "cost_multiplier") * x[day, template, pool]
            for day in data["days"]
            for template in data["templates"]
            for pool in data["labor_pools"]
        ),
        "minimize",
    )

    for day in data["days"]:
        day_type = data["calendar"][day]["day_type"]
        for period in data["periods"]:
            for skill in coverage_skills(data):
                lhs = quicksum(
                    x[day, template, pool]
                    * f(data["labor_pools"][pool], "skill_multiplier")
                    * role_contribution(data, data["templates"][template]["role_id"], skill)
                    for template in data["templates"]
                    for pool in data["labor_pools"]
                    if template_covers(data, template, period)
                )
                model.addCons(lhs >= derived_requirement(data, day, period, skill), name=f"cover[{day},{period},{skill}]")

            handoff_key = (day_type, period)
            if handoff_key in data["handoff"]:
                lhs = quicksum(
                    x[day, template, pool] * f(data["labor_pools"][pool], "skill_multiplier")
                    for template, row in data["templates"].items()
                    for pool in data["labor_pools"]
                    if template_covers(data, template, period) and int(float(row["handoff_capable"])) == 1
                )
                model.addCons(
                    lhs >= f(data["handoff"][handoff_key], "min_handoff_capable_staff"),
                    name=f"handoff[{day},{period}]",
                )

        for row in data["lead_continuity"]:
            if row["day_type"] != day_type:
                continue
            first = quicksum(
                x[day, template, pool]
                * f(data["labor_pools"][pool], "skill_multiplier")
                * role_contribution(data, data["templates"][template]["role_id"], "lead")
                for template in data["templates"]
                for pool in data["labor_pools"]
                if template_covers(data, template, row["period_id"])
            )
            second = quicksum(
                x[day, template, pool]
                * f(data["labor_pools"][pool], "skill_multiplier")
                * role_contribution(data, data["templates"][template]["role_id"], "lead")
                for template in data["templates"]
                for pool in data["labor_pools"]
                if template_covers(data, template, row["next_period_id"])
            )
            max_delta = f(row, "max_lead_delta")
            model.addCons(first - second <= max_delta, name=f"lead_delta_pos[{day},{row['period_id']}]")
            model.addCons(second - first <= max_delta, name=f"lead_delta_neg[{day},{row['period_id']}]")

    budget = f(data["budgets"][("weekly_labor_cost",)], "limit")
    model.addCons(
        quicksum(
            f(data["templates"][template], "cost_per_staff") * f(data["labor_pools"][pool], "cost_multiplier") * x[day, template, pool]
            for day in data["days"]
            for template in data["templates"]
            for pool in data["labor_pools"]
        ) <= budget,
        name="weekly_labor_budget",
    )

    relief = quicksum(
        x[day, template, pool]
        for day in data["days"]
        for template, row in data["templates"].items()
        for pool, pool_row in data["labor_pools"].items()
        if pool_row["contract_type"] == "RELIEF"
    )
    total = quicksum(x[day, template, pool] for day in data["days"] for template in data["templates"] for pool in data["labor_pools"])
    model.addCons(relief <= float(data["config"]["relief_share_cap"]) * total, name="relief_share_cap")

    for row in data["night_recovery"]:
        start_periods = {item.strip() for item in row["morning_start_periods"].split("|") if item.strip()}
        late = quicksum(
            x[row["from_day"], template, pool]
            for template, template_row in data["templates"].items()
            for pool, pool_row in data["labor_pools"].items()
            if pool_row["contract_type"] == "REGULAR" and template_covers(data, template, row["late_period_id"])
        )
        early = quicksum(
            x[row["to_day"], template, pool]
            for template, template_row in data["templates"].items()
            for pool, pool_row in data["labor_pools"].items()
            if pool_row["contract_type"] == "REGULAR" and template_row["start_period_id"] in start_periods
        )
        model.addCons(
            late + early <= f(row, "max_regular_staff_combined"),
            name=f"night_recovery[{row['from_day']},{row['to_day']}]",
        )

    for row in data["weekly_contract_limits"]:
        expr = quicksum(
            x[day, template, pool]
            for day in data["days"]
            for template, template_row in data["templates"].items()
            for pool, pool_row in data["labor_pools"].items()
            if template_row["role_id"] == row["role_id"] and pool_row["contract_type"] == row["contract_type"]
        )
        model.addCons(expr >= f(row, "min_assignments"), name=f"weekly_min[{row['role_id']},{row['contract_type']}]")
        model.addCons(expr <= f(row, "max_assignments"), name=f"weekly_max[{row['role_id']},{row['contract_type']}]")

    for day in data["days"]:
        for pool, pool_row in data["labor_pools"].items():
            daily = quicksum(x[day, template, pool] for template in data["templates"])
            avail = data["pool_daily_availability"][(day, pool)]
            model.addCons(daily >= f(avail, "min_assignments"), name=f"pool_daily_min[{day},{pool}]")
            model.addCons(daily <= f(avail, "max_assignments"), name=f"pool_daily_max[{day},{pool}]")
    for pool, pool_row in data["labor_pools"].items():
        weekly = quicksum(x[day, template, pool] for day in data["days"] for template in data["templates"])
        model.addCons(weekly >= f(pool_row, "min_weekly_assignments"), name=f"pool_weekly_min[{pool}]")
        model.addCons(weekly <= f(pool_row, "max_weekly_assignments"), name=f"pool_weekly_max[{pool}]")

    return model, data, {"assign": x}


def write_solution(path: Path, model: Model, data: dict, variables: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    x = variables["assign"]
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(fobj, fieldnames=["variable", "day", "template_id", "labor_pool_id", "staff_count"])
        writer.writeheader()
        for day in data["days"]:
            for template in data["templates"]:
                for pool in data["labor_pools"]:
                    value = model.getVal(x[day, template, pool])
                    if value is None or not math.isfinite(float(value)):
                        value = 0.0
                    rounded = round(float(value))
                    if abs(float(value) - rounded) <= 1e-5:
                        value = rounded
                    if abs(float(value)) > 1e-8:
                        writer.writerow(
                            {
                                "variable": "assign",
                                "day": day,
                                "template_id": template,
                                "labor_pool_id": pool,
                                "staff_count": value,
                            }
                        )


def solve(env_dir: Path, output: Path, time_limit: float, mip_gap: float, quiet: bool) -> dict:
    model, data, variables = build_model(env_dir)
    model.setParam("limits/time", float(time_limit))
    model.setParam("limits/gap", float(mip_gap))
    if quiet:
        model.setParam("display/verblevel", 0)
    model.optimize()

    status = str(model.getStatus())
    if status.lower() not in {"optimal", "timelimit", "gaplimit"}:
        raise RuntimeError(f"reference solve ended with status {status}")

    write_solution(output, model, data, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {evaluation}")

    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None

    return {
        "status": status,
        "objective": float(evaluation["objective"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": {
            key: evaluation[key]
            for key in ("total_labor_cost", "total_staff_assignments", "relief_assignments")
        },
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_26 reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_26_reference_solution.csv"))
    parser.add_argument("--time-limit", type=float, default=300.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = solve(args.env_dir, args.output, args.time_limit, args.mip_gap, args.quiet)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

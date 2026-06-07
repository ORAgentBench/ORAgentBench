#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

import sys
_THIS_FILE = Path(__file__).resolve()
if len(_THIS_FILE.parents) > 3:
    sys.path.insert(0, str(_THIS_FILE.parents[3] / "scripts"))
import scip_compat as gp
from scip_compat import SCIP

from evaluate_solution import (
    DEFAULT_ENV_DIR,
    day_matches_scope,
    evaluate,
    load_data,
    shift_end,
    shift_start,
    to_bool,
)


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[gp.Model, dict[str, gp.tupledict], dict[str, Any]]:
    data = load_data(env_dir)
    weights = data["config"]["objective_weights"]
    days = data["days"]
    day_order = data["day_order"]
    day_index = data["day_index"]
    shifts = data["shifts"]
    contracts = data["contracts"]
    nurses = data["nurses"]
    abilities = data["abilities"]
    coverage = data["coverage"]
    forbidden_successions = data["forbidden_successions"]
    weekend_days = data["weekend_days"]
    status_codes = [code for code in data["config"].get("special_status_codes", {"A": "", "S": ""}) if code != "R"]

    coverage_keys = set(coverage)
    assignment_index = [
        (nurse, day, shift, skill)
        for nurse, shift, skill in abilities
        for day in day_order
        if (day, data["shifts"][shift]["period"], skill) in coverage_keys
    ]
    status_index = [(nurse, day, status) for nurse in nurses for day in day_order for status in status_codes]
    model = gp.Model("processed_real_nurse_rostering")
    x = model.addVars(assignment_index, vtype=SCIP.BINARY, name="assign")
    status = model.addVars(status_index, vtype=SCIP.BINARY, name="status")

    objective_terms: list[Any] = []
    options_by_nurse_day: dict[tuple[str, str], list[tuple[str, str, str, str]]] = defaultdict(list)
    options_by_nurse_day_shift: dict[tuple[str, str, str], list[tuple[str, str, str, str]]] = defaultdict(list)
    options_by_nurse_day_period: dict[tuple[str, str, str], list[tuple[str, str, str, str]]] = defaultdict(list)
    options_by_nurse_day_period_skill: dict[tuple[str, str, str, str], list[tuple[str, str, str, str]]] = defaultdict(list)
    for key in assignment_index:
        nurse, day, shift, _skill = key
        period = shifts[shift]["period"]
        options_by_nurse_day[(nurse, day)].append(key)
        options_by_nurse_day_shift[(nurse, day, shift)].append(key)
        options_by_nurse_day_period[(nurse, day, period)].append(key)
        options_by_nurse_day_period_skill[(nurse, day, period, key[3])].append(key)
        if not to_bool(abilities[(nurse, shift, key[3])]["standard"]):
            objective_terms.append(float(weights["standard_shift"]) * x[key])

    def work_expr(nurse: str, day: str) -> gp.LinExpr:
        return gp.quicksum(x[key] for key in options_by_nurse_day[(nurse, day)])

    def status_expr(nurse: str, day: str) -> gp.LinExpr:
        return gp.quicksum(status[nurse, day, code] for code in status_codes)

    def event_expr(nurse: str, day: str) -> gp.LinExpr:
        return work_expr(nurse, day) + status_expr(nurse, day)

    def period_expr(nurse: str, day: str, period: str, skill: str = "") -> gp.LinExpr:
        if skill:
            return gp.quicksum(x[key] for key in options_by_nurse_day_period_skill[(nurse, day, period, skill)])
        return gp.quicksum(x[key] for key in options_by_nurse_day_period[(nurse, day, period)])

    for nurse in nurses:
        for day in day_order:
            model.addConstr(event_expr(nurse, day) <= 1, name=f"one_roster_state_per_day[{nurse},{day}]")

    insufficient = model.addVars(list(coverage), lb=0.0, name="insufficient_staffing")
    understaff = model.addVars(list(coverage), lb=0.0, name="understaffing")
    exceeding = model.addVars(list(coverage), lb=0.0, name="exceeding_staffing")
    for cov_key, row in coverage.items():
        day, period, skill = cov_key
        assigned = gp.quicksum(
            x[nurse, day, shift, skill]
            for nurse in nurses
            for shift in shifts
            if shifts[shift]["period"] == period and (nurse, day, shift, skill) in x
        )
        model.addConstr(
            assigned + insufficient[cov_key] >= int(row["min_required"]),
            name=f"minimum_staffing[{day},{period},{skill}]",
        )
        model.addConstr(
            assigned + understaff[cov_key] >= int(row["optimal_required"]),
            name=f"optimal_staffing[{day},{period},{skill}]",
        )
        model.addConstr(
            assigned - exceeding[cov_key] <= int(row["optimal_required"]),
            name=f"exceeding_staffing[{day},{period},{skill}]",
        )
        model.addConstr(assigned <= int(row["max_allowed"]), name=f"maximum_staffing[{day},{period},{skill}]")
        objective_terms.append(float(weights["insufficient_staffing"]) * insufficient[cov_key])
        objective_terms.append(float(weights["understaffing"]) * understaff[cov_key])
        objective_terms.append(float(weights["exceeding_staffing"]) * exceeding[cov_key])

    rest_rules_by_contract: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in data["contract_rest_rules"]:
        rest_rules_by_contract[row["contract_id"]].append(
            (int(row["number_of_consecutive_assignments"]), int(row["min_rest_minutes"]))
        )

    dayoff_rules_by_contract: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in data["contract_dayoff_rules"]:
        dayoff_rules_by_contract[row["contract_id"]].append(
            (int(row["number_of_preceding_working_days"]), int(row["min_days_off"]))
        )

    counted_assignment_exprs: dict[tuple[str, str], gp.LinExpr] = {}

    for nurse, nrow in nurses.items():
        contract = contracts[nrow["contract_id"]]
        working_weekdays = {
            item.strip()
            for item in contract.get("working_weekdays", "").split(";")
            if item.strip()
        }
        counted_assignment = {
            day: work_expr(nurse, day)
            + (
                status_expr(nurse, day)
                if days[day]["weekday"] in working_weekdays
                else gp.LinExpr()
            )
            for day in day_order
        }
        for day, expr in counted_assignment.items():
            counted_assignment_exprs[(nurse, day)] = expr
        total_assignments = gp.quicksum(counted_assignment[day] for day in day_order)
        average_minutes = int(float(contract.get("average_work_minutes", 0) or 0))
        total_minutes = average_minutes * total_assignments
        model.addConstr(
            total_assignments >= int(contract["min_assignments"]),
            name=f"minimum_assignments[{nurse}]",
        )
        model.addConstr(
            total_assignments <= int(contract["max_assignments"]),
            name=f"maximum_assignments[{nurse}]",
        )
        model.addConstr(
            total_minutes >= int(contract["min_work_minutes"]),
            name=f"minimum_working_time[{nurse}]",
        )
        model.addConstr(
            total_minutes <= int(contract["max_work_minutes"]),
            name=f"maximum_working_time[{nurse}]",
        )

        max_work = int(contract["max_consecutive_working_days"])
        for start in range(0, len(day_order) - max_work):
            window = day_order[start : start + max_work + 1]
            model.addConstr(gp.quicksum(counted_assignment[day] for day in window) <= max_work)

        max_off = int(contract["max_consecutive_days_off"])
        for start in range(0, len(day_order) - max_off):
            window = day_order[start : start + max_off + 1]
            model.addConstr(gp.quicksum(counted_assignment[day] for day in window) >= 1)

        for required_work, required_off in dayoff_rules_by_contract.get(nrow["contract_id"], []):
            for start in range(0, len(day_order) - required_work - required_off + 1):
                preceding = day_order[start : start + required_work]
                following = day_order[start + required_work : start + required_work + required_off]
                model.addConstr(
                    gp.quicksum(counted_assignment[day] for day in preceding)
                    + gp.quicksum(counted_assignment[day] for day in following)
                    <= required_work + required_off - 1,
                    name=f"recovery_day_after_work_streak[{nurse},{start},{required_work},{required_off}]",
                )

        rest_rules = rest_rules_by_contract.get(
            nrow["contract_id"], [(1, int(contract["min_rest_minutes"]))]
        )
        for pos, day in enumerate(day_order[:-1]):
            next_day = day_order[pos + 1]
            for left in options_by_nurse_day[(nurse, day)]:
                for right in options_by_nurse_day[(nurse, next_day)]:
                    _n1, _d1, prev_shift, _prev_skill = left
                    _n2, _d2, next_shift, _next_skill = right
                    rest = shift_start(pos + 1, shifts[next_shift]) - shift_end(pos, shifts[prev_shift])
                    if (prev_shift, next_shift) in forbidden_successions:
                        model.addConstr(x[left] + x[right] <= 1)
                    for required_streak, min_rest in rest_rules:
                        if rest >= min_rest or pos - required_streak + 1 < 0:
                            continue
                        streak_window = day_order[pos - required_streak + 1 : pos + 1]
                        model.addConstr(
                            x[left]
                            + x[right]
                            + gp.quicksum(counted_assignment[streak_day] for streak_day in streak_window)
                            <= required_streak + 1,
                            name=f"rest_after_streak[{nurse},{day},{next_day},{prev_shift},{next_shift},{required_streak}]",
                        )

        for row in data["period_consecutiveness_rules"]:
            period = row["period"]
            skill = row["skill_id"].strip()
            min_run = int(row["min_consecutive_assignments"])
            max_run = int(row["max_consecutive_assignments"])
            pwork = {day: period_expr(nurse, day, period, skill) for day in day_order}
            for start in range(0, len(day_order) - max_run):
                window = day_order[start : start + max_run + 1]
                model.addConstr(
                    gp.quicksum(pwork[day] for day in window) <= max_run,
                    name=f"max_consecutive_period[{nurse},{period},{start}]",
                )
            if min_run > 1:
                for start in range(len(day_order)):
                    for run_len in range(1, min_run):
                        end = start + run_len
                        if end > len(day_order):
                            continue
                        run_days = day_order[start:end]
                        boundary_terms: list[Any] = []
                        boundary_constant = 0
                        if start == 0:
                            boundary_constant += 1
                        else:
                            boundary_terms.append(1 - pwork[day_order[start - 1]])
                        if end == len(day_order):
                            boundary_constant += 1
                        else:
                            boundary_terms.append(1 - pwork[day_order[end]])
                        model.addConstr(
                            gp.quicksum(pwork[day] for day in run_days)
                            + gp.quicksum(boundary_terms)
                            + boundary_constant
                            <= run_len + 1,
                            name=f"min_consecutive_period[{nurse},{period},{start},{run_len}]",
                        )

        min_night_gap = int(contract["minimum_night_gap_days"])
        for start in range(0, len(day_order) - min_night_gap):
            window = day_order[start : start + min_night_gap + 1]
            night_expr = gp.quicksum(
                x[key]
                for day in window
                for key in options_by_nurse_day_shift[(nurse, day, "NIGHT")]
            )
            model.addConstr(night_expr <= 1)

        model.addConstr(
            gp.quicksum(counted_assignment[day] for day in day_order if to_bool(days[day]["is_sunday"]))
            <= int(contract["max_sundays"])
        )
        model.addConstr(
            gp.quicksum(work_expr(nurse, day) for day in day_order if to_bool(days[day]["is_holiday"]))
            <= int(contract["max_holidays"])
        )

        weekend_indicators = []
        enforce_weekend_count = int(contract["max_weekends"]) < len(weekend_days)
        for weekend_id, wdays in weekend_days.items():
            if to_bool(contract["complete_weekend"]) and len(wdays) == 2:
                model.addConstr(counted_assignment[wdays[0]] == counted_assignment[wdays[1]])
            if enforce_weekend_count:
                weekend_work = model.addVar(vtype=SCIP.BINARY, name=f"weekend_work[{nurse},{weekend_id}]")
                worked_expr = gp.quicksum(counted_assignment[day] for day in wdays)
                for day in wdays:
                    model.addConstr(weekend_work >= counted_assignment[day])
                model.addConstr(weekend_work <= worked_expr)
                weekend_indicators.append(weekend_work)
        if enforce_weekend_count:
            model.addConstr(gp.quicksum(weekend_indicators) <= int(contract["max_weekends"]))

    for row in data["preassignments"]:
        nurse = row["nurse_id"]
        day = row["day"]
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        if row["assignment_type"] == "fixed_off":
            if hard:
                model.addConstr(event_expr(nurse, day) == 0)
            else:
                objective_terms.append(penalty * event_expr(nurse, day))
        elif row["assignment_type"] == "fixed_rest":
            if hard:
                model.addConstr(event_expr(nurse, day) == 0)
            else:
                objective_terms.append(penalty * event_expr(nurse, day))
        elif row["assignment_type"] == "fixed_status":
            code = row["shift_id"]
            if code not in status_codes:
                raise ValueError(f"Fixed status is not modeled: {code}")
            if hard:
                model.addConstr(status[nurse, day, code] == 1)
            else:
                objective_terms.append(penalty * (1 - status[nurse, day, code]))
        elif row["assignment_type"] == "fixed_shift":
            key = (nurse, day, row["shift_id"], row["skill_id"])
            if key not in x:
                raise ValueError(f"Fixed assignment is not eligible: {key}")
            if hard:
                model.addConstr(x[key] == 1)
            else:
                objective_terms.append(penalty * (1 - x[key]))

    for row in data["preferences"]:
        nurse = row["nurse_id"]
        day = row["day"]
        shift = row["shift_id"].strip()
        skill = row["skill_id"].strip()
        penalty = float(row["penalty"])
        if row["preference_type"] == "prefer_off":
            objective_terms.append(penalty * event_expr(nurse, day))
        else:
            matching = [
                key
                for key in options_by_nurse_day[(nurse, day)]
                if (not shift or key[2] == shift) and (not skill or key[3] == skill)
            ]
            expr = gp.quicksum(x[key] for key in matching)
            if row["preference_type"] == "avoid_assignment":
                objective_terms.append(penalty * expr)
            elif row["preference_type"] == "prefer_assignment":
                objective_terms.append(penalty * (1 - expr))

    for row in data["incompatibilities"]:
        nurse_a = row["nurse_id_a"]
        nurse_b = row["nurse_id_b"]
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        scope = row["scope"]
        shift_filter = row["shift_id"].strip()
        for day in day_order:
            if scope == "same_day":
                if hard:
                    model.addConstr(event_expr(nurse_a, day) + event_expr(nurse_b, day) <= 1)
                else:
                    v = model.addVar(vtype=SCIP.BINARY, name=f"incompat[{row['rule_id']},{day}]")
                    model.addConstr(v >= event_expr(nurse_a, day) + event_expr(nurse_b, day) - 1)
                    objective_terms.append(penalty * v)
            elif scope == "same_shift":
                shift_ids = [shift_filter] if shift_filter else list(shifts)
                for shift in shift_ids:
                    expr_a = gp.quicksum(x[key] for key in options_by_nurse_day_shift[(nurse_a, day, shift)])
                    expr_b = gp.quicksum(x[key] for key in options_by_nurse_day_shift[(nurse_b, day, shift)])
                    if hard:
                        model.addConstr(expr_a + expr_b <= 1)
                    else:
                        v = model.addVar(vtype=SCIP.BINARY, name=f"incompat[{row['rule_id']},{day},{shift}]")
                        model.addConstr(v >= expr_a + expr_b - 1)
                        objective_terms.append(penalty * v)

    for row in data["workteam_rules"]:
        shift = row["shift_id"]
        team = {item for item in row["nurse_ids"].split(";") if item}
        min_members = int(row["min_members"])
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        for day in day_order:
            if not day_matches_scope(days[day], row["day_scope"]):
                continue
            expr = gp.quicksum(
                x[key]
                for nurse in team
                for key in options_by_nurse_day_shift[(nurse, day, shift)]
            )
            if hard:
                model.addConstr(expr >= min_members)
            else:
                slack = model.addVar(lb=0.0, name=f"workteam_slack[{row['rule_id']},{day}]")
                model.addConstr(slack >= min_members - expr)
                objective_terms.append(penalty * slack)

    for row in data["charge_coverage_rules"]:
        period = row["period"]
        required_skill = row["skill_id"].strip()
        team = {item for item in row["nurse_ids"].split(";") if item}
        min_members = int(row["min_members"])
        hard = to_bool(row["hard"])
        penalty = float(row["penalty"])
        for day in day_order:
            if not day_matches_scope(days[day], row["day_scope"]):
                continue
            period_keys = [
                key
                for nurse in nurses
                for key in options_by_nurse_day_period[(nurse, day, period)]
            ]
            if not period_keys:
                continue
            team_expr = gp.quicksum(
                x[key]
                for nurse in team
                for key in (
                    options_by_nurse_day_period_skill[(nurse, day, period, required_skill)]
                    if required_skill
                    else options_by_nurse_day_period[(nurse, day, period)]
                )
            )
            active = model.addVar(vtype=SCIP.BINARY, name=f"charge_period_active[{row['rule_id']},{day}]")
            for key in period_keys:
                model.addConstr(active >= x[key])
            if hard:
                model.addConstr(team_expr >= min_members * active)
            else:
                slack = model.addVar(lb=0.0, name=f"charge_coverage_slack[{row['rule_id']},{day}]")
                model.addConstr(slack >= min_members * active - team_expr)
                objective_terms.append(penalty * slack)

    def scoped_days(scope: str) -> list[str]:
        return [day for day in day_order if day_matches_scope(days[day], scope)]

    def fairness_metric_expr(row: dict[str, str], nurse: str) -> gp.LinExpr:
        metric = row["metric"]
        selected_days = scoped_days(row["day_scope"])
        if metric == "counted_assignments":
            return gp.quicksum(counted_assignment_exprs[(nurse, day)] for day in selected_days)
        if metric == "period_assignments":
            period = row["period"]
            skill = row["skill_id"].strip()
            return gp.quicksum(period_expr(nurse, day, period, skill) for day in selected_days)
        if metric == "status_assignments":
            status_code = row["status_code"].strip()
            if status_code not in status_codes:
                return gp.LinExpr()
            return gp.quicksum(status[nurse, day, status_code] for day in selected_days)
        raise ValueError(f"Unknown fairness metric: {metric}")

    for row in data["fairness_rules"]:
        rule_nurses = [item for item in row["nurse_ids"].split(";") if item]
        if not rule_nurses:
            continue
        high = model.addVar(lb=0.0, ub=len(day_order), name=f"fairness_high[{row['rule_id']}]")
        low = model.addVar(lb=0.0, ub=len(day_order), name=f"fairness_low[{row['rule_id']}]")
        for nurse in rule_nurses:
            expr = fairness_metric_expr(row, nurse)
            model.addConstr(high >= expr, name=f"fairness_high_bound[{row['rule_id']},{nurse}]")
            model.addConstr(low <= expr, name=f"fairness_low_bound[{row['rule_id']},{nurse}]")
        allowed = int(row["allowed_difference"])
        if to_bool(row["hard"]):
            model.addConstr(high - low <= allowed, name=f"hard_fairness[{row['rule_id']}]")
        else:
            slack = model.addVar(lb=0.0, name=f"fairness_slack[{row['rule_id']}]")
            model.addConstr(slack >= high - low - allowed)
            objective_terms.append(float(row["penalty"]) * slack)

    model.setObjective(gp.quicksum(objective_terms), SCIP.MINIMIZE)
    return model, {"assign": x, "status": status}, data


def write_solution(path: Path, variables: dict[str, gp.tupledict]) -> None:
    x = variables["assign"]
    status = variables["status"]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["nurse_id", "day", "shift_id", "skill_id"])
        writer.writeheader()
        status_rows = [
            (nurse, day, code, "")
            for nurse, day, code in status.keys()
            if status[nurse, day, code].X > 0.5
        ]
        assignment_rows = [
            (nurse, day, shift, skill)
            for nurse, day, shift, skill in x.keys()
            if x[nurse, day, shift, skill].X > 0.5
        ]
        for nurse, day, shift, skill in sorted(status_rows + assignment_rows, key=lambda k: (k[1], k[0], k[2], k[3])):
            writer.writerow(
                {
                    "nurse_id": nurse,
                    "day": day,
                    "shift_id": shift,
                    "skill_id": skill,
                }
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve the processed real nurse rostering reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_ENV_DIR / "submissions" / "solution.csv")
    parser.add_argument("--time-limit", type=float, default=120.0)
    parser.add_argument("--mip-gap", type=float, default=0.0005)
    parser.add_argument("--quiet", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    model, variables, _data = build_model(args.env_dir)
    model.Params.TimeLimit = args.time_limit
    model.Params.SCIPGap = args.mip_gap
    if args.quiet:
        model.Params.OutputFlag = 0
    model.optimize()
    if model.SolCount == 0:
        raise RuntimeError("No feasible roster found by the reference solver.")
    write_solution(args.output, variables)
    evaluation = evaluate(args.output, args.env_dir)
    print(
        json.dumps(
            {
                "solver_status": int(model.Status),
                "objective": model.ObjVal,
                "best_bound": model.ObjBound,
                "mip_gap": model.SCIPGap,
                "evaluation": evaluation,
            },
            indent=2,
            sort_keys=True,
        )
    )


if __name__ == "__main__":
    main()

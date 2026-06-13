#!/usr/bin/env python3
"""Small, executable 1D cutting-stock column-generation example."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass

from pyscipopt import Model, SCIP_PARAMSETTING, quicksum


@dataclass(frozen=True)
class MasterResult:
    objective: float
    duals: tuple[float, ...]
    values: tuple[float, ...]


def initial_patterns(widths: list[int], roll_width: int) -> list[tuple[int, ...]]:
    patterns: list[tuple[int, ...]] = []
    for item, width in enumerate(widths):
        quantity = roll_width // width
        if quantity <= 0:
            raise ValueError(f"item width {width} exceeds roll width {roll_width}")
        pattern = [0] * len(widths)
        pattern[item] = quantity
        patterns.append(tuple(pattern))
    return patterns


def solve_master(
    patterns: list[tuple[int, ...]],
    demands: list[int],
    integer: bool,
) -> MasterResult:
    model = Model("cutting_stock_master")
    model.hideOutput()
    if not integer:
        model.setPresolve(SCIP_PARAMSETTING.OFF)

    variable_type = "I" if integer else "C"
    use = [
        model.addVar(lb=0.0, vtype=variable_type, name=f"use[{j}]")
        for j in range(len(patterns))
    ]
    rows = [
        model.addCons(
            quicksum(patterns[j][i] * use[j] for j in range(len(patterns)))
            >= demands[i],
            name=f"demand[{i}]",
            modifiable=not integer,
        )
        for i in range(len(demands))
    ]
    model.setObjective(quicksum(use), "minimize")
    model.optimize()
    if model.getStatus() != "optimal":
        raise RuntimeError(f"master status: {model.getStatus()}")

    duals = (
        tuple(model.getDualsolLinear(row) for row in rows)
        if not integer
        else tuple()
    )
    values = tuple(model.getVal(variable) for variable in use)
    return MasterResult(model.getObjVal(), duals, values)


def solve_pricing(
    widths: list[int],
    roll_width: int,
    duals: tuple[float, ...],
) -> tuple[tuple[int, ...], float]:
    model = Model("cutting_stock_pricing")
    model.hideOutput()
    count = [
        model.addVar(
            lb=0,
            ub=roll_width // width,
            vtype="I",
            name=f"count[{i}]",
        )
        for i, width in enumerate(widths)
    ]
    model.addCons(
        quicksum(widths[i] * count[i] for i in range(len(widths)))
        <= roll_width,
        name="roll_width",
    )
    model.setObjective(
        quicksum(duals[i] * count[i] for i in range(len(widths))),
        "maximize",
    )
    model.optimize()
    if model.getStatus() != "optimal":
        raise RuntimeError(f"pricing status: {model.getStatus()}")

    pattern = tuple(int(round(model.getVal(variable))) for variable in count)
    reduced_cost = 1.0 - model.getObjVal()
    return pattern, reduced_cost


def solve_cutting_stock(
    widths: list[int],
    demands: list[int],
    roll_width: int,
    tolerance: float = 1e-7,
    max_iterations: int = 100,
) -> dict:
    if len(widths) != len(demands) or not widths:
        raise ValueError("widths and demands must have equal nonzero length")
    if any(width <= 0 for width in widths):
        raise ValueError("widths must be positive integers")
    if any(demand < 0 for demand in demands):
        raise ValueError("demands must be nonnegative integers")

    patterns = initial_patterns(widths, roll_width)
    signatures = set(patterns)
    history: list[dict] = []

    for iteration in range(1, max_iterations + 1):
        master = solve_master(patterns, demands, integer=False)
        pattern, reduced_cost = solve_pricing(widths, roll_width, master.duals)
        history.append(
            {
                "iteration": iteration,
                "lp_objective": master.objective,
                "columns": len(patterns),
                "pricing_pattern": list(pattern),
                "reduced_cost": reduced_cost,
            }
        )
        if reduced_cost >= -tolerance:
            break
        if pattern in signatures:
            raise RuntimeError(
                "pricing returned a duplicate improving pattern; check dual signs or tolerance"
            )
        if not any(pattern):
            raise RuntimeError("pricing returned an empty improving pattern")
        signatures.add(pattern)
        patterns.append(pattern)
    else:
        raise RuntimeError("column generation reached max_iterations")

    lp_result = solve_master(patterns, demands, integer=False)
    integer_result = solve_master(patterns, demands, integer=True)
    selected = [
        {"pattern": list(patterns[j]), "rolls": int(round(value))}
        for j, value in enumerate(integer_result.values)
        if value > tolerance
    ]
    produced = [
        sum(entry["pattern"][i] * entry["rolls"] for entry in selected)
        for i in range(len(widths))
    ]
    if any(produced[i] < demands[i] for i in range(len(demands))):
        raise AssertionError("integer master solution does not cover demand")

    return {
        "roll_width": roll_width,
        "widths": widths,
        "demands": demands,
        "lp_bound": lp_result.objective,
        "integer_objective": integer_result.objective,
        "gap": (
            integer_result.objective - lp_result.objective
        ) / max(1.0, abs(integer_result.objective)),
        "patterns_generated": len(patterns),
        "selected_patterns": selected,
        "produced": produced,
        "history": history,
    }


def parse_int_list(raw: str) -> list[int]:
    return [int(value.strip()) for value in raw.split(",") if value.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--roll-width", type=int, default=10)
    parser.add_argument("--widths", default="3,4")
    parser.add_argument("--demands", default="4,3")
    args = parser.parse_args()
    result = solve_cutting_stock(
        parse_int_list(args.widths),
        parse_int_list(args.demands),
        args.roll_width,
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import sys

from pyscipopt import Model, quicksum

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evaluate_solution import (  # noqa: E402
    DEFAULT_ENV_DIR,
    compute_components,
    evaluate,
    f,
    i,
    load_data,
    pattern_metrics,
    pattern_rule_errors,
)


def enumerate_cut_vectors(size_ids: list[str], max_pieces: int):
    counts: dict[str, int] = {size_id: 0 for size_id in size_ids}

    def rec(index: int, remaining: int):
        if index == len(size_ids):
            if sum(counts.values()) > 0:
                yield dict(counts)
            return
        size_id = size_ids[index]
        for qty in range(remaining + 1):
            counts[size_id] = qty
            yield from rec(index + 1, remaining - qty)
        counts[size_id] = 0

    yield from rec(0, max_pieces)


def generate_patterns(data: dict) -> list[dict]:
    size_ids = list(data["sizes"])
    max_pieces = int(data["config"]["max_pieces_per_pipe"])
    patterns: list[dict] = []
    for lot_id in data["lots"]:
        feasible_vectors = [
            cuts
            for cuts in enumerate_cut_vectors(size_ids, max_pieces)
            if not pattern_rule_errors(data, lot_id, cuts)
        ]
        for shift_id in data["shifts"]:
            for cuts in feasible_vectors:
                metrics = pattern_metrics(data, lot_id, shift_id, cuts)
                patterns.append(
                    {
                        "lot_id": lot_id,
                        "shift_id": shift_id,
                        "cuts": cuts,
                        "metrics": metrics,
                    }
                )
    return patterns


def build_model(env_dir: Path = DEFAULT_ENV_DIR) -> tuple[Model, dict, dict]:
    data = load_data(env_dir)
    patterns = generate_patterns(data)
    if not patterns:
        raise RuntimeError("no feasible cutting patterns generated")
    model = Model("IndustryOR_96_northline_pipe_cutting")

    max_active = int(data["config"]["max_active_patterns"])
    x = {
        p: model.addVar(lb=0.0, vtype="I", name=f"x[{p}]")
        for p in range(len(patterns))
    }
    y = {
        p: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"y[{p}]")
        for p in range(len(patterns))
    }
    lot_used = {
        lot_id: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"lot_used[{lot_id}]")
        for lot_id in data["lots"]
    }
    rank_used = {
        rank: model.addVar(lb=0.0, ub=1.0, vtype="B", name=f"rank_used[{rank}]")
        for rank in range(1, max_active + 1)
    }

    objective = quicksum(
        x[p]
        * (
            f(data["lots"][patterns[p]["lot_id"]], "base_cost")
            + patterns[p]["metrics"]["per_pipe_minutes"]
            * f(data["shifts"][patterns[p]["shift_id"]], "labor_cost_per_minute")
        )
        for p in range(len(patterns))
    )
    objective += quicksum(
        y[p]
        * patterns[p]["metrics"]["setup_minutes"]
        * f(data["shifts"][patterns[p]["shift_id"]], "labor_cost_per_minute")
        for p in range(len(patterns))
    )
    objective += quicksum(
        rank_used[rank]
        * f(data["rank_surcharges"][rank], "surcharge_rate")
        * float(data["config"]["reference_pipe_value"])
        for rank in rank_used
    )
    for size_id, size in data["sizes"].items():
        produced = quicksum(patterns[p]["cuts"].get(size_id, 0) * x[p] for p in range(len(patterns)))
        objective += (produced - f(size, "demand_units")) * f(size, "surplus_penalty")
    model.setObjective(objective, "minimize")

    for p, pattern in enumerate(patterns):
        lot = data["lots"][pattern["lot_id"]]
        model.addCons(x[p] <= f(lot, "available_pipes") * y[p], name=f"activate_ub[{p}]")
        model.addCons(x[p] >= y[p], name=f"activate_lb[{p}]")

    for size_id, size in data["sizes"].items():
        produced = quicksum(patterns[p]["cuts"].get(size_id, 0) * x[p] for p in range(len(patterns)))
        model.addCons(produced >= f(size, "demand_units"), name=f"demand_min[{size_id}]")
        model.addCons(
            produced <= f(size, "demand_units") + f(size, "max_surplus_units"),
            name=f"demand_max[{size_id}]",
        )

    for lot_id, lot in data["lots"].items():
        lot_total = quicksum(x[p] for p, pattern in enumerate(patterns) if pattern["lot_id"] == lot_id)
        model.addCons(lot_total <= f(lot, "available_pipes") * lot_used[lot_id], name=f"lot_cap[{lot_id}]")
        model.addCons(lot_total >= f(lot, "min_release_pipes") * lot_used[lot_id], name=f"lot_release[{lot_id}]")

    for shift_id, shift in data["shifts"].items():
        shift_patterns = [p for p, pattern in enumerate(patterns) if pattern["shift_id"] == shift_id]
        minutes = quicksum(
            patterns[p]["metrics"]["per_pipe_minutes"] * x[p]
            + patterns[p]["metrics"]["setup_minutes"] * y[p]
            for p in shift_patterns
        )
        model.addCons(minutes <= f(shift, "available_minutes"), name=f"shift_minutes[{shift_id}]")
        model.addCons(quicksum(y[p] for p in shift_patterns) <= f(shift, "max_pattern_setups"), name=f"shift_setups[{shift_id}]")

    active_count = quicksum(y[p] for p in range(len(patterns)))
    model.addCons(active_count <= max_active, name="max_active_patterns")
    model.addCons(quicksum(rank_used[rank] for rank in rank_used) == active_count, name="rank_count")
    for rank in range(1, max_active):
        model.addCons(rank_used[rank] >= rank_used[rank + 1], name=f"rank_prefix[{rank}]")

    for row in data["shift_commitments"]:
        keys = [p for p, pattern in enumerate(patterns) if pattern["shift_id"] == row["shift_id"]]
        produced = quicksum(patterns[p]["cuts"].get(row["size_id"], 0) * x[p] for p in keys)
        model.addCons(produced >= f(row, "min_units", 0.0), name=f"commit_min[{row['shift_id']},{row['size_id']}]")
        if row.get("max_units", "").strip():
            model.addCons(produced <= f(row, "max_units"), name=f"commit_max[{row['shift_id']},{row['size_id']}]")

    return model, data, {"patterns": patterns, "x": x, "y": y}


def write_solution(path: Path, model: Model, variables: dict) -> None:
    rows: list[dict[str, str | int]] = []
    used: list[tuple[int, int]] = []
    for p, var in variables["x"].items():
        value = int(round(model.getVal(var)))
        if value > 0:
            used.append((p, value))
    used.sort(key=lambda item: (-item[1], variables["patterns"][item[0]]["lot_id"], variables["patterns"][item[0]]["shift_id"], item[0]))
    for rank, (p, value) in enumerate(used, start=1):
        pattern = variables["patterns"][p]
        pattern_id = f"P{rank:03d}"
        rows.append(
            {
                "row_type": "use",
                "pattern_id": pattern_id,
                "lot_id": pattern["lot_id"],
                "shift_id": pattern["shift_id"],
                "rank": rank,
                "size_id": "",
                "quantity": value,
            }
        )
        for size_id, qty in pattern["cuts"].items():
            if qty > 0:
                rows.append(
                    {
                        "row_type": "cut",
                        "pattern_id": pattern_id,
                        "lot_id": pattern["lot_id"],
                        "shift_id": pattern["shift_id"],
                        "rank": "",
                        "size_id": size_id,
                        "quantity": qty,
                    }
                )
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as fobj:
        writer = csv.DictWriter(
            fobj,
            fieldnames=["row_type", "pattern_id", "lot_id", "shift_id", "rank", "size_id", "quantity"],
        )
        writer.writeheader()
        writer.writerows(rows)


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
    write_solution(output, model, variables)
    evaluation = evaluate(output, env_dir)
    if not evaluation["feasible"]:
        raise RuntimeError(f"reference solution failed evaluator: {evaluation}")
    try:
        best_bound = float(model.getDualbound())
    except Exception:
        best_bound = None
    result = {
        "status": status,
        "objective": float(evaluation["total_cost"]),
        "total_cost": float(evaluation["total_cost"]),
        "best_bound": best_bound,
        "mip_gap": mip_gap,
        "time_limit_seconds": time_limit,
        "solution_path": str(output),
        "evaluation": evaluation,
        "objective_components": {
            key: evaluation[key]
            for key in ("raw_pipe_cost", "labor_cost", "rank_surcharge", "surplus_penalty", "active_patterns", "total_cost")
        },
    }
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Solve IndustryOR_96 reference model.")
    parser.add_argument("--env-dir", type=Path, default=DEFAULT_ENV_DIR)
    parser.add_argument("--output", type=Path, default=Path("/private/tmp/IndustryOR_96_reference_solution.csv"))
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

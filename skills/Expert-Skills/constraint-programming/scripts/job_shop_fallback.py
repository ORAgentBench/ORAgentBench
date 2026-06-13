#!/usr/bin/env python3
"""Executable PySCIPOpt fallback for a small job-shop scheduling instance."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from pyscipopt import Model, quicksum


def default_jobs() -> list[list[dict[str, int]]]:
    return [
        [
            {"machine": 0, "duration": 3},
            {"machine": 1, "duration": 2},
            {"machine": 2, "duration": 2},
        ],
        [
            {"machine": 0, "duration": 2},
            {"machine": 2, "duration": 1},
            {"machine": 1, "duration": 4},
        ],
        [
            {"machine": 1, "duration": 4},
            {"machine": 2, "duration": 3},
        ],
    ]


def solve_job_shop(jobs: list[list[dict[str, int]]], time_limit: float) -> dict:
    if not jobs or any(not job for job in jobs):
        raise ValueError("jobs must contain at least one operation each")
    horizon = sum(operation["duration"] for job in jobs for operation in job)
    model = Model("job_shop")
    model.hideOutput()
    model.setParam("limits/time", time_limit)

    start = {}
    for job_id, job in enumerate(jobs):
        for operation_id, operation in enumerate(job):
            duration = int(operation["duration"])
            if duration <= 0:
                raise ValueError("operation durations must be positive")
            start[job_id, operation_id] = model.addVar(
                vtype="I",
                lb=0,
                ub=horizon - duration,
                name=f"start[{job_id},{operation_id}]",
            )

    for job_id, job in enumerate(jobs):
        for operation_id in range(len(job) - 1):
            model.addCons(
                start[job_id, operation_id + 1]
                >= start[job_id, operation_id] + job[operation_id]["duration"],
                name=f"precedence[{job_id},{operation_id}]",
            )

    by_machine = defaultdict(list)
    for job_id, job in enumerate(jobs):
        for operation_id, operation in enumerate(job):
            by_machine[int(operation["machine"])].append((job_id, operation_id))

    for machine, operations in by_machine.items():
        for left_index in range(len(operations)):
            for right_index in range(left_index + 1, len(operations)):
                left = operations[left_index]
                right = operations[right_index]
                left_duration = jobs[left[0]][left[1]]["duration"]
                right_duration = jobs[right[0]][right[1]]["duration"]
                before = model.addVar(
                    vtype="B",
                    name=f"before[{left[0]},{left[1]},{right[0]},{right[1]}]",
                )
                model.addCons(
                    start[right]
                    >= start[left] + left_duration - horizon * (1 - before),
                    name=f"machine_order[{machine},{left},{right}]",
                )
                model.addCons(
                    start[left]
                    >= start[right] + right_duration - horizon * before,
                    name=f"machine_order[{machine},{right},{left}]",
                )

    makespan = model.addVar(lb=0.0, name="makespan")
    for job_id, job in enumerate(jobs):
        last = len(job) - 1
        model.addCons(
            makespan >= start[job_id, last] + job[last]["duration"],
            name=f"completion[{job_id}]",
        )
    model.setObjective(makespan, "minimize")
    model.optimize()

    status = str(model.getStatus())
    if model.getNSols() == 0:
        return {"status": status, "schedule": []}

    schedule = []
    for job_id, job in enumerate(jobs):
        for operation_id, operation in enumerate(job):
            start_time = int(round(model.getVal(start[job_id, operation_id])))
            schedule.append(
                {
                    "job": job_id,
                    "operation": operation_id,
                    "machine": int(operation["machine"]),
                    "start": start_time,
                    "end": start_time + int(operation["duration"]),
                    "duration": int(operation["duration"]),
                }
            )
    schedule.sort(key=lambda row: (row["machine"], row["start"], row["job"]))
    validate_schedule(jobs, schedule)
    return {
        "status": status,
        "makespan": max(row["end"] for row in schedule),
        "objective": model.getObjVal(),
        "bound": model.getDualbound(),
        "gap": model.getGap(),
        "schedule": schedule,
    }


def validate_schedule(
    jobs: list[list[dict[str, int]]],
    schedule: list[dict[str, int]],
) -> None:
    rows = {(row["job"], row["operation"]): row for row in schedule}
    expected = sum(len(job) for job in jobs)
    if len(rows) != expected:
        raise AssertionError("missing or duplicate operation rows")

    for job_id, job in enumerate(jobs):
        for operation_id, operation in enumerate(job):
            row = rows[job_id, operation_id]
            if row["machine"] != operation["machine"]:
                raise AssertionError("machine assignment changed")
            if row["end"] - row["start"] != operation["duration"]:
                raise AssertionError("duration mismatch")
            if operation_id + 1 < len(job):
                next_row = rows[job_id, operation_id + 1]
                if row["end"] > next_row["start"]:
                    raise AssertionError("precedence violation")

    by_machine = defaultdict(list)
    for row in schedule:
        by_machine[row["machine"]].append(row)
    for machine_rows in by_machine.values():
        machine_rows.sort(key=lambda row: row["start"])
        for left, right in zip(machine_rows, machine_rows[1:]):
            if left["end"] > right["start"]:
                raise AssertionError("machine overlap")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path)
    parser.add_argument("--time-limit", type=float, default=30.0)
    args = parser.parse_args()
    jobs = json.loads(args.input.read_text()) if args.input else default_jobs()
    result = solve_job_shop(jobs, args.time_limit)
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()

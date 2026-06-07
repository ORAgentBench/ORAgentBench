# Agent Brief: Stochastic Surgery Capacity Planning

You are helping a perioperative planning team choose which elective surgeries
to run in next week's operating-room blocks. The hospital wants a plan that is
valuable in normal conditions and still resilient when case durations and
same-day emergency arrivals differ from the forecast.

This benchmark evaluates whether you can translate a stochastic operations
packet into an optimization model or a carefully validated hybrid method. The
public data is intentionally written as planning instructions and CSV tables
rather than as a solver recipe. Read all files before deciding how to build the
schedule.

Use `PySCIPOpt` to solve. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A full deterministic-equivalent
stochastic model may be tight under the five-minute solve budget, so start by
constructing a feasible schedule, then improve it with a faster MIP, scenario
decomposition, local repair, or another documented heuristic. If the run stops
on a time limit, submit the best feasible plan and explain the status.

## Situation

The hospital has a medium-sized weekly elective list, a fixed set of available
OR blocks, primary surgeon availability, daily anesthesia-team limits,
pediatric and cardiac-capable rooms, shared specialty equipment pools, a
time-bucketed PACU, and downstream ward and ICU limits. Emergency cases are not scheduled by you, but the hospital has
supplied weighted stress scenarios that consume room time, PACU space, and
recovery beds. Your submitted elective schedule will be scored by its fixed
planning cost plus expected and tail-risk operating cost across those scenarios.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/surgery_cases.csv`
- `data/surgeons.csv`
- `data/equipment_pools.csv`
- `data/or_blocks.csv`
- `data/anesthesia_limits.csv`
- `data/pacu_capacity.csv`
- `data/recovery_capacity.csv`
- `data/icu_capacity.csv`
- `data/scenarios.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the surgery
  planning notes and how your stochastic or robust approach handles them.
- `solve.py`: the script used to create the submitted schedule.
- `solution.csv`: the elective surgery schedule.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,case_id,block_id,sequence,start_minute,decision
```

Use one row for every case in `data/surgery_cases.csv`. For scheduled cases,
set `decision` to `schedule`, provide a valid `block_id`, give a positive
integer `sequence` within that block, and provide `start_minute` as the planned
case start measured from the beginning of that block's day. For deferred cases,
set `decision` to `defer` and leave `block_id`, `sequence`, and `start_minute`
blank.

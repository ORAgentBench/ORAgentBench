# Agent Brief: Overnight Bike-Share Rebalancing

You are helping a bike-share operations team prepare the overnight truck plan
before the morning commute.

This benchmark evaluates whether you can translate realistic rebalancing notes
into an optimization model. The public data is intentionally presented as an
operations packet rather than as a mathematical formulation. Read the problem
statement and the CSV files carefully before deciding what needs to be modeled.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure heuristic route builder, or solver-free
script. Set SCIP's relative gap target to `0.0005`; if the run stops on a
time limit, submit the best feasible plan and document the status.

## Situation

The operator has a small overnight fleet and a list of Citi Bike-like stations
whose starting classic-bike and e-bike inventories and morning target bands are
known. Some stations need deliveries before the first commuter wave, some are
pickup sources, some have quiet-hour access windows, and each truck has a shift
length, starting load, total capacity, e-bike rack capacity, and home depot.

The operations team wants a plan that can be executed: trucks should respect
travel time, curbside access windows, shared curb conflicts, loading time, truck
capacity, e-bike rack limits, depot stock by bike type, station dock capacity,
early-wave service targets, and neighborhood inventory guardrails.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/depots.csv`
- `data/vehicles.csv`
- `data/stations.csv`
- `data/neighborhood_targets.csv`
- `data/curbside_conflicts.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the
  rebalancing notes and how your optimization approach handles them.
- `solve.py`: the script used to create the truck plan.
- `solution.csv`: the submitted truck stop plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
vehicle_id,stop_sequence,station_id,arrival_minute,departure_minute,classic_delta,ebike_delta
```

Use one row for each station stop. Do not include depot rows. Sort stops for
each vehicle using positive integer `stop_sequence` values starting at 1.

`classic_delta` and `ebike_delta` are from the station's point of view:

- positive means the truck delivers bikes to the station,
- negative means the truck picks bikes up from the station.

At least one of the two deltas must be nonzero on every submitted stop.

Times are minutes after midnight.

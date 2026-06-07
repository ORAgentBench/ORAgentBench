# Agent Brief: Offshore Wind Maintenance Dispatch

You are helping an offshore wind operator prepare a five-day maintenance
dispatch plan for a near-shore wind farm.

This benchmark evaluates whether you can translate an operations packet into an
optimization model. The public data describes vessels, weather-filtered route
patterns, work orders, technician pools, and spare-part limits. Read all files
before deciding how to model the dispatch plan.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure heuristic route selector, or solver-free
script. Set SCIP's relative gap target to `0.0005`; if the run stops on a time
limit, submit the best feasible plan and document the status.

## Situation

The operator must choose which vessel route patterns to run each day and which
maintenance work orders to assign to those vessel-days. Some jobs are
corrective or compliance work and must be completed; some are preventive
opportunities that may be deferred at a cost. The weather forecast has already
been converted into feasible route patterns, but each route still carries
different coverage, work-hour capacity, cable-access capability, deck space,
and cost.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/vessels.csv`
- `data/turbines.csv`
- `data/route_patterns.csv`
- `data/work_orders.csv`
- `data/technician_pool.csv`
- `data/spare_inventory.csv`
- `data/vessel_sailing_limits.csv`
- `data/route_turnaround_rules.csv`
- `data/string_daily_limits.csv`
- `data/string_opportunity_rules.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the dispatch
  notes and how your optimization approach handles them.
- `solve.py`: the script used to create the dispatch plan.
- `solution.csv`: selected vessel route patterns and work-order assignments.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
record_type,day,vessel_id,pattern_id,task_id
```

Use `record_type=route` for selected route patterns and `record_type=work` for
performed work orders. List only routes that are actually sailed and work
orders that are actually performed. Preventive work orders may be omitted if
you choose to defer them.

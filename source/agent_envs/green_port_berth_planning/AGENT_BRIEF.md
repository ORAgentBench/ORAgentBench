# Agent Brief: Green Port Berth Planning

You are helping a container terminal prepare tomorrow's quayside plan. The
terminal must decide when each vessel starts service, which berth it uses, how
many quay cranes work it, and whether it connects to shore power.

This benchmark evaluates whether you can translate an operations packet into a
mixed-integer optimization model. The data is intentionally given as planning
tables rather than as a solver recipe. Read the problem statement and every CSV
file carefully before implementing the model.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a greedy dispatch rule or a solver-free script. Set
SCIP's relative gap target to `0.0005`; if the run stops on a time limit, submit
the best feasible plan and document the status.

## Situation

The terminal has five berths, three shore-power connectors, limited quay cranes,
yard blocks that can become overloaded by refrigerated containers, tide-window
requirements for deep-draft vessels, safety separation rules for hazardous
cargo, and hourly tug/channel limits on vessel starts and departures. Several
shipping services also have decarbonization commitments that require a minimum
number of shore-power calls and limit total late departure hours.

The port wants a plan that is operationally usable: compatible berths, no
overlapping berth occupancy, no overuse of quay cranes or shore-power
connectors, no yard-block overloads, respected tide and tug windows, proper
hazard separation, and service commitments met at a low total operating and
emissions cost.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/vessels.csv`
- `data/berths.csv`
- `data/handling_options.csv`
- `data/ops_connectors.csv`
- `data/crane_pool_capacity.csv`
- `data/handling_stage_patterns.csv`
- `data/adjacent_crane_interference.csv`
- `data/crane_reposition_buffers.csv`
- `data/yard_block_capacity.csv`
- `data/tide_windows.csv`
- `data/tug_windows.csv`
- `data/separation_rules.csv`
- `data/service_commitments.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the public data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the port
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the berth plan.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  validation notes.

The `solution.csv` file must have exactly these columns:

```csv
vessel_id,berth_id,start_hour,crane_count,power_mode,ops_connector
```

Use `power_mode = shore_power` when a vessel connects to a listed shore-power
connector and provide the `ops_connector`. Use `power_mode = diesel` otherwise
and leave `ops_connector` blank.

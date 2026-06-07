# Agent Brief: Robust Microgrid Islanding Dispatch

You are helping an energy-park operator prepare tomorrow's dispatch plan for a
campus microgrid with solar, wind, batteries, a bidirectional EV fleet,
dispatchable generators, demand response, and possible islanding events. The
operator needs a schedule that is economical in normal hours and still feasible
when load rises, renewable output drops, grid exchange is curtailed, and the
microgrid must carry its own reserve.

This benchmark evaluates whether you can translate a robust, scenario-based
operations packet into an optimization model or a carefully validated hybrid
method. The public data is intentionally written as planning instructions and
CSV tables rather than as a solver recipe. Read all files before deciding how
to build the dispatch.

Use `PySCIPOpt` to solve. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A full deterministic-equivalent robust
unit-commitment model may be tight under the five-minute solve budget, so start
by constructing a feasible scenario policy, then improve it with a faster MIP,
scenario decomposition, rolling repair, local search, or another documented
heuristic. If the run stops on a time limit, submit the best feasible policy
and explain the status.

## Situation

The energy park has a 24-hour planning horizon, three dispatchable generators,
two stationary batteries, two EV clusters, solar and wind forecasts, hourly
tariffs, demand-response options, maintenance-related grid limits, and eight
weighted stress scenarios. Generator commitment is a here-and-now decision:
for each generator and hour, the on/off choice must be the same in every
scenario. Dispatch, charging, curtailment, reserve, and emergency shedding are
recourse decisions that may adapt by scenario.

The plan is scored by expected operating cost plus a tail-risk surcharge across
the supplied uncertainty scenarios. Feasible plans must also survive islanded
hours, reserve requirements, generator ramping, storage and EV state-of-charge
recursions, rebound load from demand response, emissions limits, and a
grid-forming stability requirement during islanding.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/time_periods.csv`
- `data/generators.csv`
- `data/storage_units.csv`
- `data/ev_clusters.csv`
- `data/renewable_forecast.csv`
- `data/grid_limits.csv`
- `data/demand_response.csv`
- `data/scenarios.csv`
- `data/scenario_hourly.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the robust
  microgrid planning packet and how your method handles the stress scenarios.
- `solve.py`: the script used to create the submitted dispatch policy.
- `solution.csv`: the complete scenario policy.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,hour,asset_id,commit,power_kw,charge_kw,discharge_kw,soc_kwh,curtail_kw,shed_kw,reserve_kw
```

Use one row for every required asset in every scenario and hour:

- `generator` rows for each dispatchable generator.
- `storage` rows for each stationary battery.
- `ev_cluster` rows for each EV cluster.
- `grid` rows with `asset_id` equal to `grid`.
- `renewable` rows for `pv` and `wind`.
- `demand_response` rows with `asset_id` equal to `flex_load`.
- `load_shed` rows with `asset_id` equal to `critical_load`.

For generator rows, `commit` must be `0` or `1`, and the commitment for a given
generator and hour must be identical across all scenarios. For other row types,
leave `commit` blank or use `0`. Use nonnegative numeric values in the physical
columns. Grid `power_kw` is import; export is not part of this submission
schema. Use `curtail_kw` on renewable and demand-response rows, `shed_kw` on
load-shed rows, and `reserve_kw` wherever the asset is contributing upward
reserve.

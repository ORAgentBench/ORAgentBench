# Agent Brief: Urban Drainage MPC Control

You are helping a coastal city operations center choose short-horizon pump and
gate controls during a storm. The public data describe a stylized drainage
network with detention basins, gravity gates, pump stations, treatment capacity,
outfall tide limits, and several rainfall/tide scenarios.

This benchmark evaluates whether you can turn a realistic real-time control
problem into a valid optimization or hybrid method. The plan is intentionally
harder than a direct network-flow model: early controls must be shared before
the storm scenario is known, later controls can adapt by scenario, and the
evaluator checks storage dynamics, delayed inter-basin transfers, pump starts,
group staffing, rolling feeder/channel duty limits, gate ramping, tide
restrictions, treatment capacity, district service targets, first-flush
pollution penalties, and tail-risk performance.

Use `PySCIPOpt` if you build an exact or restricted MIP. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A full deterministic-equivalent model may
spend too much of the five-minute solve budget proving bounds, so create a
feasible operating policy early and then improve it. Good approaches include a
rolling-horizon model, scenario decomposition with nonanticipative repair,
large-neighborhood improvement flood-relief warm starts, or a hybrid
exact-plus-heuristic method. If the time limit is close, submit the best
feasible policy and document the checks you ran.

## Situation

For every listed scenario, decide how much water to move through each available
pump or gate during each 15-minute slot. The first few slots are treated as
locked control actions and must be identical across all scenarios. Later slots
can differ by scenario after the rainfall and tide path is known.

The evaluator reconstructs basin storage from the submitted controls, applies
capacity and overflow accounting, checks operational limits, and scores the
policy on expected operating and flood cost plus a tail-risk term for the worst
storm outcomes.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/basins.csv`
- `data/controls.csv`
- `data/control_groups.csv`
- `data/group_duty_limits.csv`
- `data/district_service.csv`
- `data/scenarios.csv`
- `data/scenario_inflows.csv`
- `data/control_availability.csv`
- `data/outfall_limits.csv`
- `data/treatment_capacity.csv`
- `data/energy_tariffs.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own validation from the data files and record it in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the drainage control model,
  scenario policy, storage dynamics with transfer delays, operating rules, and
  risk treatment.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the scenario control policy.
- `solve_log.md`: commands run, solver or heuristic status, objective estimate
  if available, and validation checks.

The `solution.csv` file must have exactly these columns:

```csv
scenario_id,slot,control_id,volume_ml
```

Rows with zero volume may be omitted. Nonzero rows must use scenario IDs,
control IDs, and slot numbers from the data.

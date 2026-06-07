# Agent Brief: Steel SCC Ladle-Energy Reschedule

You are supporting a steel plant's short-term control room. The plant must
publish a steelmaking-continuous casting schedule for one operating day and a
scenario-ready recovery plan for common disruptions. Each heat travels through
converter steelmaking, secondary refining, and continuous casting while sharing
ladles, cranes, oxygen supply, and peak-price electricity periods.

This benchmark is intentionally harder than a clean flow-shop model. A single
monolithic exact model can struggle in the five-minute benchmark budget because
the plan couples heat routes, sequence-dependent equipment setups, continuous
cast strings, ladle circulation, crane bucket limits, secondary-refining crew
and lab buckets, ladle thermal preheat capacity, temperature-loss windows,
oxygen/energy buckets, and disruption scenarios. Build a feasible schedule
first, then improve it with a fast MIP, decomposition by caster or scenario,
rolling horizon, dispatching plus local repair, large-neighborhood search, or
another documented matheuristic when that is more reliable under the time
limit.

Use `PySCIPOpt` if you build an exact or matheuristic model. Set SCIP's
relative gap target to `0.0005` when you use a MIP. If your solve hits a time
limit, submit the best feasible schedule you have and explain the feasibility
checks you ran in `submissions/solve_log.md`.

## Situation

The plant has 48 mandatory heats grouped into eight cast strings. The public
schedule must keep the same equipment and ladle assignments across the
disruption scenarios, but each scenario may shift operation start times and
choose normal or oxygen-cutback BOF operation. The goal is to complete the day
with low weighted tardiness, low temperature-loss cost, limited oxygen
shortage/venting, reasonable electricity cost, and minimal casting breaks.

The data is written as operating tables, not as a solver-ready formulation.
Read every file in `/app/data` before modeling, including the scenario and
resource-bucket tables. The hidden evaluator is not mounted in the public
environment, so build your own checks from the same public data.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/heats.csv`
- `data/casts.csv`
- `data/route_steps.csv`
- `data/machines.csv`
- `data/transition_rules.csv`
- `data/ladles.csv`
- `data/ladle_grade_compatibility.csv`
- `data/scenarios.csv`
- `data/scenario_stage_multipliers.csv`
- `data/scenario_heat_delays.csv`
- `data/oxygen_energy_slots.csv`
- `data/crane_requirements.csv`
- `data/secondary_resource_slots.csv`
- `data/secondary_resource_requirements.csv`

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: your interpretation of the planning problem and the optimization
  or heuristic method you used.
- `solve.py`: the script used to create the submitted schedule.
- `solution.csv`: the operation schedule.
- `solve_log.md`: commands run, method status, objective or score if available,
  and feasibility checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,heat_id,stage,machine_id,start_min,ladle_id,cast_id,caster_id,oxygen_mode,notes
```

Use one `operation` row for every required heat-stage pair in every scenario.
The `stage` values come from the heat's route in `route_steps.csv`; every heat
has exactly one casting stage. Use `start_min` as an integer minute from the
start of the planning horizon. Use the same `machine_id` and `ladle_id` for a
given heat-stage or heat across all scenarios. The `oxygen_mode` field is
`normal` or `cutback`; cutback may only be used on BOF operations and represents
a slower, oxygen-saving converter mode.

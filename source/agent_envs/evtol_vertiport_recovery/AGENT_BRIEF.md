# Agent Brief: eVTOL Vertiport Recovery

You are advising an advanced air mobility operator that runs passenger eVTOL
service across a small metro vertiport network. The operator must decide which
requests to accept before the exact operating disruption is known, then produce
a scenario-specific aircraft schedule with passenger flights, repositioning
flights, and battery charging.

This benchmark evaluates whether you can turn a realistic UAM recovery packet
into a working optimization model or a carefully validated hybrid method. The
public data is intentionally written as operating tables rather than as a solver
recipe. Read all files before choosing an approach.

Use `PySCIPOpt` to solve when you build a MIP. Set
SCIP's relative gap target to `0.0005`. A full deterministic-equivalent model
with aircraft sequencing, charging, vertiport capacity, route closures, noise
quotas, and multi-scenario service commitments is likely to be tight under the
five-minute solve budget. It is acceptable, and probably wise, to first build a
fast feasible policy using a greedy insertion, rolling horizon, scenario
decomposition, repair heuristic, restricted candidate schedule, or a hybrid
exact-plus-heuristic method, then improve it while time remains.

## Situation

The same accepted request set must be supportable under the listed weather and
equipment scenarios. In each scenario, aircraft begin at their home vertiports
with scenario-adjusted state of charge and release times. Schedules must keep
aircraft locations and battery state consistent while respecting route
availability, route duration, charging limits, pad use, charger use, corridor
capacity, time-specific airspace controls, grid headroom, local departure-noise
quotas, mandatory aircraft standby windows, emergency reserve requirements, and
minimum service floors by market and origin.

The evaluator checks the submitted policy exactly against the fixed public
data. Feasible schedules are scored by risk-adjusted expected profit.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/vertiports.csv`
- `data/aircraft.csv`
- `data/routes.csv`
- `data/requests.csv`
- `data/scenarios.csv`
- `data/scenario_route_availability.csv`
- `data/scenario_aircraft_availability.csv`
- `data/grid_prices.csv`
- `data/time_slots.csv`
- `data/origin_service_floors.csv`
- `data/request_groups.csv`
- `data/aircraft_service_windows.csv`
- `data/emergency_reserve_requirements.csv`
- `data/corridor_slot_controls.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the public data and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the acceptance and scenario
  scheduling policy, including how battery charging, uncertainty, and capacity
  interactions are handled.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the accepted request set and scenario schedules.
- `solve_log.md`: commands run, solver or heuristic status, solution summary,
  and validation notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,aircraft_id,request_id,origin,destination,start_slot,end_slot,energy_kwh,quantity,decision
```

Use `accept` rows for first-stage request decisions, `flight` rows for
passenger-carrying scenario flights, `reposition` rows for empty aircraft
movements, and `charge` rows for battery charging sessions.

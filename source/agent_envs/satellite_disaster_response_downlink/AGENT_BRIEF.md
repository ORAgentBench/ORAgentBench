# Agent Brief: Satellite Disaster-Response Downlink

You are helping an Earth-observation mission operations team plan a short
disaster-response horizon. Several agile satellites can image flood, wildfire,
storm-surge, urban-damage, river, and landslide requests, store the imagery
onboard, and downlink it through a small ground-station network. The exact cloud
and station-disruption scenario is unknown when the imaging plan is chosen, but
the downlink plan can adapt after the scenario is known.

This benchmark evaluates whether you can translate coupled space-operations
rules into a working optimization model or a carefully validated hybrid method.
The task is intentionally more difficult than a direct assignment model:
observation choices are shared across scenarios, while storage, energy, rolling
thermal load, antenna use, downlink rates, regional ingest capacity,
critical-service floors, and tail-risk value are checked scenario by scenario.

Use `PySCIPOpt` to solve. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A full deterministic-equivalent model can
be tight under a five-minute solve budget, so build a feasible policy early and
then improve it with a restricted-window MIP, rolling horizon, scenario
decomposition, large-neighborhood repair warm start, or another
documented acceleration method. If time expires, submit the best feasible policy
and report its status.

## Situation

The operator needs a two-stage plan:

- choose which image requests to observe, on which satellite and slot;
- for each listed disruption scenario, choose how the observed image data is
  downlinked before request deadlines.

The evaluator reconstructs the satellite memory, energy, and rolling thermal
states, contact and antenna usage, disaster-region ingest usage,
scenario-specific image usability, delivered critical requests, regional
coverage, expected profit, and tail-risk loss.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/satellites.csv`
- `data/ground_stations.csv`
- `data/requests.csv`
- `data/observation_windows.csv`
- `data/downlink_windows.csv`
- `data/region_ingest_capacity.csv`
- `data/scenarios.csv`
- `data/scenario_observation_quality.csv`
- `data/scenario_downlink_multipliers.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record them in `submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the first-stage observation plan,
  scenario downlink recourse, storage, energy, thermal handling, ingest
  capacity, service floors, and risk treatment.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the observation and scenario downlink policy.
- `solve_log.md`: commands run, solver status, objective or score if available,
  and validation checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,satellite_id,slot,request_id,ground_station,mode,quantity
```

Use `observe` rows for first-stage imaging decisions. Use `downlink` rows for
scenario-specific data transfers.

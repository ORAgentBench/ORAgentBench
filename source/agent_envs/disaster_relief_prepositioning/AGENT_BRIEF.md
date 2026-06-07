# Agent Brief: Disaster Relief Prepositioning

You are advising a regional emergency management agency before the next major
disaster season. The agency must decide which relief warehouses to activate and
how many water, meal, and medical kits to pre-position before the exact event is
known. After one of the listed disaster scenarios occurs, it must route supplies
over the first 72 hours, assign limited vehicle fleets, buy limited emergency
stock, and leave a small amount of demand unmet at a high penalty.

This benchmark evaluates whether you can translate a two-stage stochastic
relief-logistics packet into a working optimization model or a carefully
validated hybrid method. The public data is intentionally written as planning
tables and operating rules rather than as a solver recipe. Read all files before
deciding how to build the plan.

Use `PySCIPOpt` to solve. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A full deterministic-equivalent model
contains many scenario-period routing and fleet decisions and may be tight under
the five-minute solve budget, so first construct a feasible policy and then
improve it with a fast MIP, scenario decomposition, repair heuristic, restricted
lane set, or another documented acceleration method. If the run reaches a time
limit, submit the best feasible policy and explain its status.

## Situation

The agency has candidate warehouses, uncertain scenario demand, damaged road
capacities, warehouse usability losses, period-by-period response targets,
limited emergency procurement, finite vehicle fleets, and minimum service and
fairness expectations. Your submitted plan includes both first-stage
preparedness decisions and scenario-by-scenario, period-by-period recourse
decisions. The evaluator checks the policy exactly against the fixed public data
and scores the expected plus tail-risk relief cost.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/warehouses.csv`
- `data/items.csv`
- `data/zones.csv`
- `data/lanes.csv`
- `data/periods.csv`
- `data/fleet_types.csv`
- `data/warehouse_fleet.csv`
- `data/scenarios.csv`
- `data/scenario_demands.csv`
- `data/scenario_warehouse_availability.csv`
- `data/scenario_period_lane_impacts.csv`
- `data/period_service_targets.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the preparedness and recourse
  decisions, including how the stochastic or robust risk terms and response
  periods are handled.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the warehouse, inventory, shipment, procurement, and unmet
  demand policy.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,period_id,warehouse_id,zone_id,item_id,fleet_type,quantity,decision
```

Use `warehouse` rows for activation decisions, `inventory` rows for
pre-positioned stock, `ship` rows for scenario-period shipments with a fleet
type, `procure` rows for scenario-period emergency procurement, and `unmet` rows
for remaining scenario-period demand.

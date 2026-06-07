# Agent Brief: Synchromodal Freight Recovery

You are helping a logistics service provider protect a three-day container
transport plan on a Rhine-Alpine style corridor. The company sells modal-free
delivery promises to shippers, then chooses a mix of inland waterway, rail, and
truck services before the week starts. After disruptions are revealed, the
dispatcher may re-plan each accepted shipment across the remaining scheduled
services and spot truck capacity.

This benchmark evaluates whether you can turn a stochastic synchromodal
transport packet into a useful optimization model or a carefully documented
hybrid method. The public files describe the business rules and the data; they
are not a solver recipe. Read every table before choosing your approach.

Use `PySCIPOpt` to solve. Set SCIP's relative gap
target to `0.0005` when you use a MIP. A monolithic deterministic-equivalent
model with path, reservation, recourse, capacity, and tail-risk decisions may
struggle inside the five-minute benchmark budget. Build a feasible plan early,
then improve it with a tighter path formulation, scenario decomposition, local
repair, rolling-horizon selection, a matheuristic, or another fast method. If
time expires, submit the best feasible policy and describe the status.

## Situation

The public data includes booked container orders, scheduled transport services,
terminal handling rules, scenario-specific service disruptions, terminal
throughput cuts, and risk/cost settings. You must decide which orders to accept,
which scheduled services to reserve in advance for accepted orders, and how each
accepted order will actually move in every disruption scenario.

The score is based on first-stage booking and rejection costs plus expected
scenario operating cost and a tail-risk penalty. Feasibility matters first: a
cheap policy that misses capacity, commodity, transfer, or scenario-delivery
rules will be rejected.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/orders.csv`
- `data/terminals.csv`
- `data/lanes.csv`
- `data/operator_contracts.csv`
- `data/service_requirements.csv`
- `data/transfer_rules.csv`
- `data/scenarios.csv`
- `data/scenario_lane_adjustments.csv`
- `data/scenario_terminal_limits.csv`
- `data/terminal_resource_limits.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the public data files and record them in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the freight
  planning packet and how your stochastic or heuristic method handles recourse.
- `solve.py`: the script used to create the submitted policy.
- `solution.json`: the accepted orders, reserved base paths, and per-scenario
  recourse paths.
- `solve_log.md`: commands run, solver status, objective or score if available,
  and validation checks.

The `solution.json` file must contain an `orders` list. Include one object for
every order in `data/orders.csv`.

For a rejected order, set:

```json
{"order_id": "O01", "accept": false, "reserved_path": [], "scenario_plans": []}
```

For an accepted order, set `accept` to `true`, provide a nonempty
`reserved_path` list of lane IDs, and provide one `scenario_plans` entry for
every scenario:

```json
{
  "order_id": "O01",
  "accept": true,
  "reserved_path": ["L05", "L16"],
  "scenario_plans": [
    {"scenario_id": "S01", "path": ["L05", "L16"]},
    {"scenario_id": "S07", "path": ["L06"]}
  ]
}
```

Paths must be ordered lane sequences from the order origin to the order
destination. Use public lane IDs exactly as written.

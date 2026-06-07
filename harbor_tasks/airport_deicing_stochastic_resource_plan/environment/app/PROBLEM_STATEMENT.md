# Airport Deicing Stochastic Resource Plan

A hub airport operations team is preparing for a winter weather window. Before the exact storm intensity is known, it must stage deicing trucks and Type I / Type IV fluid at deicing zones. After the storm scenario is realized, the same staged resources are used to serve departure flight banks.

The plan should minimize expected delay and cancellation cost while accounting for truck staging, fluid usage, glycol runoff exposure, and a tail-risk penalty for the largest total unserved-flight shortfall observed in any scenario. The task abstracts away exact aircraft sequencing, but it keeps the operational resource trade-offs that matter for a deicing desk: pad capacity, aircraft size eligibility, runway-side access, fluid storage, and scenario-dependent service productivity.

# Agent Brief

Plan a winter-storm deicing resource posture for a hub airport. Read `/app/data`, write a complete mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.

## Data

- `config.json`: fleet-wide truck and fluid budgets, shift length, staging costs, and tail-risk penalty.
- `zones.csv`: deicing zone side, aircraft size capability, truck slots, fluid storage, glycol capture rate, and taxi delay.
- `flight_banks.csv`: bank runway side, aircraft size, scheduled flights, priority segment, delay/cancellation costs, fluid needs, service time, and minimum service rate.
- `scenarios.csv`: probability, snow condition, service-time multiplier, fluid-use multiplier, and runoff multiplier.
- `scenario_bank_demand.csv`: realized deicing demand by flight bank in each scenario.

## Planning Rules

Stage a nonnegative integer number of trucks at each deicing zone and nonnegative gallons of Type I and Type IV fluid at each zone. The staged trucks must fit the zone truck slots and the total staged trucks must not exceed the airport budget. Staged fluid must fit each zone's storage limits and the airport-wide fluid budgets.

A flight bank can be served at a zone only if the zone can handle the bank's aircraft size and either serves the same runway side or is a central/overflow zone. Scenario service for a bank may not exceed realized scenario demand. Every bank with a stated minimum service rate must meet that share of its scenario demand in every scenario.

For each scenario and zone, the served aircraft must fit the work minutes provided by the staged trucks after the scenario service-time multiplier is applied. Type I and Type IV usage in each scenario must not exceed the staged gallons at the zone. Glycol runoff exposure is based on fluid used at the zone, the zone capture rate, and the scenario runoff multiplier.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,zone_id,scenario_id,bank_id,value`

Use:

- `truck` rows for staged trucks by zone. Leave `scenario_id` and `bank_id` blank.
- `type_i` rows for staged Type I fluid gallons by zone. Leave `scenario_id` and `bank_id` blank.
- `type_iv` rows for staged Type IV fluid gallons by zone. Leave `scenario_id` and `bank_id` blank.
- `serve` rows for scenario service decisions. Put scenario, bank, and zone ids in the row.

Truck and served-flight values should be integer quantities. Fluid values may be fractional gallons. Include one `truck`, one `type_i`, and one `type_iv` row for every zone. Zero service rows may be omitted.

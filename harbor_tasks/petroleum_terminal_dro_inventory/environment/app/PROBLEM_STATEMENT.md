# Petroleum Terminal DRO Inventory

A regional distribution center coordinates refined-fuel inventory for a network
of terminals, depots, and retail or critical-use fueling points. The planning
team must decide regular inbound shipments from supply terminals to depots
before demand and disruption conditions are known, then provide a dispatch
policy that describes how each demand scenario would be served from the depots
and, if necessary, emergency spot-market carriers.

The operating goal is to minimize total cost while protecting service for
critical fuel users under distributional ambiguity. The checker evaluates the
regular inbound plan plus the scenario response costs using an ambiguity
stress rule: most weight follows the empirical scenario probabilities, but a
specified fraction of probability mass may concentrate on the most expensive
observed stress scenario. This rewards plans that do not look cheap only under
the average case.

You are planning a six-day regional fuel replenishment and response policy for
a downstream petroleum distributor. Work only with the files in `/app/data` and
submit artifacts under `/app/submissions`.

## Data

All data are in `/app/data`.

- `config.json`: planning horizon and scoring parameters.
- `products.csv`: fuel products, holding costs, emergency procurement costs,
  shortage penalties, and carbon-cost factors.
- `periods.csv`: the six planning days.
- `terminals.csv`: candidate petroleum terminals.
- `depots.csv`: depot starting inventory, product tank capacities, and reserve
  levels.
- `stations.csv`: retail or critical-use fueling points and priority classes.
- `station_tanks.csv`: station-product tank capacities, starting inventory,
  emergency reserve levels, and minimum daily service fractions.
- `terminal_product_capacity.csv`: nominal loading capacity by terminal, day,
  and product.
- `terminal_depot_lanes.csv`: regular inbound lanes from terminals to depots,
  including daily lane limits, cost, and carbon intensity.
- `terminal_depot_commitments.csv`: minimum take-or-pay quantities that must be
  lifted on selected terminal-depot-product lanes.
- `depot_fleet.csv`: daily outbound tanker capacity and stop limits at each
  depot.
- `depot_product_shift_capacity.csv`: depot loading-shift limits by day and
  product; these represent product-specific rack, driver, and safety-staff
  availability inside the depot.
- `depot_station_lanes.csv`: feasible depot-to-station delivery lanes by
  product, with route classes, daily lane limits, cost, and carbon intensity.
- `scenarios.csv`: empirical stress scenarios and their baseline probabilities.
- `scenario_demands.csv`: station-product demand by scenario and day.
- `scenario_terminal_capacity.csv`: scenario-specific terminal loading
  multipliers by day and product.
- `scenario_lane_impacts.csv`: scenario-specific depot-to-station route
  capacity multipliers.
- `scenario_emergency_caps.csv`: total emergency spot-market capacity by
  scenario and product.

## Decisions

Your submitted policy has two parts.

First, regular inbound shipments from terminals to depots are chosen once and
used in every scenario. These shipments must be loadable even under the
scenario-specific terminal capacity multipliers. The plan must also honor
take-or-pay terminal-depot commitments, even when those commitments make
inventory positioning less convenient.

Second, for each scenario, day, station, and product, your response policy may
dispatch product from depots to stations and may use emergency spot-market
carriers. The policy must respect depot inventory, station tank space, route
capacity after disruption multipliers, depot daily outbound capacity,
product-specific depot loading-shift capacity, active delivery stop limits, and
emergency procurement caps. Shortage is allowed only within the station-product
daily service floor and is heavily penalized.

Critical and remote locations carry stricter service expectations through their
station-product service floor and reserve data. Depot reserves must remain
available at the end of every day, so a policy that drains a depot to satisfy a
single scenario will fail validation.

## Submission Schema
Required outputs:

- `/app/submissions/model.md`: your mathematical modeling notes and main
  assumptions.
- `/app/submissions/solve.py`: a script that builds the solution from the
  public data.
- `/app/submissions/solution.csv`: the replenishment and scenario-response
  policy in the required schema.
- `/app/submissions/solve_log.md`: commands run, solver or heuristic status,
  objective if available, and validation checks.

The score rewards feasible policies with low regular terminal-to-depot
replenishment cost and low distributionally robust scenario cost.

Write `/app/submissions/solution.csv` with exactly these columns:

```csv
row_type,scenario_id,period_id,origin_id,destination_id,product_id,quantity
```

Allowed row types:

- `inbound`: a regular terminal-to-depot replenishment. Leave `scenario_id`
  blank. `origin_id` is a terminal, `destination_id` is a depot.
- `delivery`: a scenario-specific depot-to-station delivery. `scenario_id` is
  required. `origin_id` is a depot, `destination_id` is a station.
- `emergency`: a scenario-specific emergency spot-market delivery. `scenario_id`
  is required. `origin_id` must be `EMERGENCY`, `destination_id` is a station.

Quantities are in kiloliters and must be nonnegative finite numbers. Omitted
feasible movements are treated as zero.

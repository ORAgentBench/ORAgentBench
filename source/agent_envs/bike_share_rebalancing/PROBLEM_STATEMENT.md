# Problem Statement

## Background

This task is inspired by the 2024 INFORMS Journal on Computing article
"A Data-Driven Optimization Framework for Static Rebalancing Operations in
Bike Sharing Systems" and its public IJOC companion repository. The paper
studies static overnight rebalancing for the New York City Citi Bike system.

The full city instance is much larger than needed for this benchmark. This
environment uses a synthetic, anonymized, medium-size operating slice that keeps
the paper's core decision: route a small truck fleet to move bicycles from
surplus stations to deficit stations before the morning demand wave.

## Planning Goal

Create an overnight truck plan that leaves stations close to their morning
classic-bike and e-bike inventory target bands while using a limited vehicle
fleet responsibly. The plan should avoid impossible curbside stops, shared curb
conflicts, truck overloads, e-bike rack overloads, station overflow, depot-stock
violations, and poor neighborhood coverage.

The operator is willing to trade off driving and handling cost against residual
morning imbalance. The exact scoring weights are in `data/config.json`.

## Time, Travel, and Service

Time is measured in minutes after midnight. A truck starts from its home depot
at `shift_start_minute`, visits zero or more stations, and returns to the same
depot by `shift_end_minute`.

Travel minutes are derived from the public coordinates in `data/depots.csv` and
`data/stations.csv`:

```text
travel_minutes = ceil(base_travel_minutes
                      + manhattan_minutes_per_grid
                        * (abs(x1 - x2) + abs(y1 - y2)))
```

The values of `base_travel_minutes` and `manhattan_minutes_per_grid` are in
`data/config.json`.

At each station, service time is:

```text
service_fixed_minutes
  + service_minutes_per_classic * abs(classic_delta)
  + service_minutes_per_ebike * abs(ebike_delta)
```

The truck may wait if it arrives before a feasible service time, but waiting is
not credited as work.

## Inventory Movement

Each submitted station stop changes truck load and station inventory for two
bike types. Positive `classic_delta` or `ebike_delta` means the truck unloads
that bike type into the station. Negative values mean the truck removes that
bike type from the station. A single stop may exchange both types, such as
removing classic bikes while delivering e-bikes.

Classic-bike and e-bike station inventories must each stay nonnegative after
every submitted stop. Their combined inventory must never exceed dock capacity.
The final inventory of each type is compared with its own target band.
Shortage below the band and surplus above the band are allowed but penalized by
the corresponding station priority.

Truck classic and e-bike loads must each stay nonnegative after every stop. The
combined load must not exceed `capacity_bikes`, and e-bike load must not exceed
`ebike_capacity`. Trucks start with the listed `initial_classic_load` and
`initial_ebike_load`. A depot must have enough starting stock of each bike type
to support its vehicles' net deliveries and must retain at least the listed
ending minimums.

## Access and Routing Rules

Every station has a curbside access window. A station stop's arrival and
departure must both fall inside that window. Some stations require first-wave
inventory: by `first_wave_end_minute`, completed service at that station must
leave at least `early_classic_min` classic bikes and `early_ebike_min` e-bikes.
If a first-wave station receives bikes, the delivery service must be completed
by that deadline.

Stations have `allowed_classic_direction` and `allowed_ebike_direction`:

- `delivery`: the station may only receive bikes.
- `pickup`: the station may only provide bikes.
- `both`: either direction is allowed.

The direction rule is checked separately for each bike type. If a truck visits
a station, the total absolute transfer across both types must be at least
`min_transfer_if_visited`. Across all trucks, a station may be visited no more
than `max_visits` times.

Each vehicle also has `max_station_stops`, limiting the number of station stops
on that route.

Some stations share constrained curbside access. Stations listed in the same
`conflict_group` in `data/curbside_conflicts.csv` may not be serviced at
overlapping times, even if different trucks are used.

## Neighborhood Guardrails

The operator does not want to fix one commuter district by draining another.
For each neighborhood group in `data/neighborhood_targets.csv`, the final total
classic-bike inventory and final total e-bike inventory must fall inside their
listed guardrail bands.

## Objective

The hidden evaluator computes feasibility first. Infeasible plans receive no
numeric score. Among feasible plans, lower score is better:

```text
total_score =
  fixed dispatch costs for vehicles with at least one stop
  + route travel minutes * vehicle travel cost
  + station service minutes * handling cost
  + weighted final classic-bike and e-bike shortage penalties
  + weighted final classic-bike and e-bike surplus penalties
```

For each station and bike type:

```text
classic_shortage = max(0, target_classic_min - final_classic_inventory)
classic_surplus = max(0, final_classic_inventory - target_classic_max)
ebike_shortage = max(0, target_ebike_min - final_ebike_inventory)
ebike_surplus = max(0, final_ebike_inventory - target_ebike_max)
```

Penalty weights are listed in `data/config.json`.

## Data Dictionary

`data/config.json`

- Source links, time convention, travel formula, and scoring weights.

`data/depots.csv`

- `depot_id`, `depot_name`: home depot identifier and label.
- `x_coord`, `y_coord`: anonymized planning coordinates.
- `starting_classic_bikes`, `starting_ebikes`: bikes available to support the
  depot's vehicles.
- `ending_classic_min`, `ending_ebikes_min`: minimum stock that should remain
  after net deliveries.

`data/vehicles.csv`

- `vehicle_id`: truck identifier.
- `depot_id`: start and end depot.
- `capacity_bikes`: maximum load.
- `ebike_capacity`: maximum e-bikes that can be carried on the truck's e-bike
  rack positions.
- `initial_classic_load`, `initial_ebike_load`: load at shift start.
- `shift_start_minute`, `shift_end_minute`: route timing limits.
- `max_station_stops`: route stop limit.
- `home_zone`: operating geography note.
- `fixed_dispatch_cost`, `travel_cost_per_minute`: operating-cost weights.

`data/stations.csv`

- `station_id`, `station_name`: anonymized station label.
- `neighborhood`: group used for neighborhood guardrails.
- `x_coord`, `y_coord`: anonymized planning coordinates.
- `dock_capacity`: total physical station capacity shared by both bike types.
- `initial_classic_bikes`, `initial_ebikes`: station state before rebalancing.
- `target_classic_min`, `target_classic_max`, `target_ebike_min`,
  `target_ebike_max`: desired morning inventory bands.
- `early_classic_min`, `early_ebike_min`: first-wave inventory requirements.
- `priority_classic`, `priority_ebike`: service importance for residual
  imbalance.
- `allowed_classic_direction`, `allowed_ebike_direction`: delivery, pickup, or
  both for each bike type.
- `curbside_start_minute`, `curbside_end_minute`: service access window.
- `service_fixed_minutes`, `service_minutes_per_classic`,
  `service_minutes_per_ebike`: handling-time rule.
- `min_transfer_if_visited`: minimum absolute transfer when a stop is used.
- `max_visits`: maximum number of stops across all trucks.
- `first_wave_delivery_required`, `first_wave_end_minute`: early-delivery rule.
- `notes`: operating explanation.

`data/curbside_conflicts.csv`

- `conflict_group`: shared curb or shared curb crew.
- `station_id`: station in the conflict group.
- `note`: operating explanation.

`data/neighborhood_targets.csv`

- `neighborhood`: station group.
- `min_total_classic`, `max_total_classic`: final classic-bike guardrail.
- `min_total_ebikes`, `max_total_ebikes`: final e-bike guardrail.
- `note`: operating explanation.


## Submission Format

Submit one row for each station stop:

```csv
vehicle_id,stop_sequence,station_id,arrival_minute,departure_minute,classic_delta,ebike_delta
V1,1,S002,42,52,-12,-2
V1,2,S001,69,84,8,4
```

Do not include depot rows. The evaluator infers each route's departure from and
return to the vehicle's listed depot.

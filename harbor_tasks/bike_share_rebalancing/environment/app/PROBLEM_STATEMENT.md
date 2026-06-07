# Problem Statement

## Agent Brief: Overnight Bike-Share Rebalancing

You are assisting a bike-share operations team in preparing an overnight truck
rebalancing plan ahead of the morning demand peak.

This benchmark tests whether realistic operational notes can be interpreted and
translated into an optimization model. The public data are provided as an
operations packet rather than as a ready-made mathematical formulation. The
problem statement and CSV files should therefore be read carefully before
deciding which decisions, constraints, and costs must be represented.

## Planning Goal

Create an overnight routing and rebalancing plan for the available truck fleet.
The plan should leave each station as close as possible to its desired morning
inventory range for both classic bikes and e-bikes.

The plan must also respect operational limits, including curbside access,
shared curb conflicts, truck capacity, e-bike rack capacity, station capacity,
depot stock requirements, and neighborhood-level balance rules.

The operator is willing to trade off route travel time, handling effort, and
dispatch cost against any remaining morning inventory imbalance. The scoring
weights used for these tradeoffs are provided in `data/config.json`.

## Time, Travel, and Service

Time is measured in minutes after midnight. Each truck begins its route at its
home depot at the vehicle's shift start time, visits zero or more stations, and
returns to the same depot no later than its shift end time.

Travel time is computed from the anonymized coordinates of depots and stations.
The travel-time rule uses a fixed base travel component plus a Manhattan-distance
component based on the coordinate difference between the origin and destination.
The result is rounded up to the nearest whole minute. The relevant travel-time
parameters are provided in `data/config.json`.

When a truck stops at a station, the service duration depends on both a fixed
station service time and the number of bikes transferred. Classic-bike and
e-bike transfers may have different handling times. Service time is based on
the absolute number of bikes moved, regardless of whether they are picked up or
delivered.

A truck may arrive early and wait before service begins if needed, but waiting
time does not count as productive work or handling time.

## Inventory Movement

Each submitted station stop changes both the truck load and the station
inventory for classic bikes and e-bikes.

A positive `classic_delta` or `ebike_delta` means the truck delivers that bike
type to the station. A negative value means the truck removes that bike type
from the station. A single stop may involve both bike types and may even move
them in opposite directions, such as picking up classic bikes while delivering
e-bikes.

After every stop, each station's classic-bike inventory and e-bike inventory
must remain nonnegative. The combined number of bikes at the station must also
never exceed the station's dock capacity.

At the end of the plan, each station's final classic-bike and e-bike inventory
is compared with its target range. Inventory below the target minimum and
inventory above the target maximum are both allowed, but they incur penalties.
These penalties depend on the station's priority weights for each bike type.

Truck loads must also remain feasible throughout the route. Each truck's classic
and e-bike loads must remain nonnegative after every stop. The combined load
cannot exceed the truck's total bike capacity, and the number of e-bikes on the
truck cannot exceed its e-bike rack capacity.

Each truck starts with the initial classic-bike and e-bike load listed in the
vehicle data. At the depot level, there must be enough starting stock of each
bike type to support all net deliveries made by that depot's vehicles. The depot
must also retain at least its required ending minimum stock for each bike type.

## Access and Routing Rules

Every station has a curbside access window. If a station is visited, both the
arrival time and the departure time for that stop must fall within the station's
allowed curbside window.

Some stations have first-wave inventory requirements. For these stations, the
completed service by the first-wave deadline must leave at least the required
minimum number of classic bikes and e-bikes. If such a station receives bikes,
the delivery service must be completed by the first-wave deadline.

Each station specifies an allowed movement direction for classic bikes and for
e-bikes separately. A bike type marked as `delivery` may only be delivered to
the station. A bike type marked as `pickup` may only be removed from the station.
A bike type marked as `both` may move in either direction.

If a truck visits a station, the stop must transfer at least the station's
minimum required number of bikes in total across both bike types. A submitted
stop cannot be a zero-transfer visit.

Across the entire fleet, each station may be visited no more than its listed
maximum number of times. Each vehicle also has a maximum number of station stops
allowed on its route.

Some stations share constrained curbside access. Stations in the same conflict
group may not be serviced during overlapping time intervals, even if they are
visited by different trucks.

## Neighborhood Guardrails

The operator wants to avoid improving one commuter district by creating an
unacceptable shortage or surplus in another.

For each neighborhood group, the final total number of classic bikes must stay
within the neighborhood's classic-bike guardrail band. The final total number of
e-bikes must similarly stay within the neighborhood's e-bike guardrail band.

These guardrails apply to aggregate final inventory across all stations in the
same neighborhood.

## Objective

The hidden evaluator first checks feasibility. If a submitted plan violates the
feasibility rules, it receives no numeric score.

Among feasible plans, a lower score is better. The score combines the following
components:

- fixed dispatch costs for vehicles that are actually used,
- travel-time costs for each vehicle route,
- handling costs based on station service time,
- weighted penalties for final classic-bike shortages,
- weighted penalties for final classic-bike surpluses,
- weighted penalties for final e-bike shortages,
- weighted penalties for final e-bike surpluses.

For each station and bike type, shortage is the amount by which final inventory
falls below the lower end of the target band. Surplus is the amount by which
final inventory exceeds the upper end of the target band. If final inventory is
inside the target band, there is no shortage or surplus penalty for that bike
type.

All scoring weights are provided in `data/config.json`.

## Data Dictionary

`data/config.json`

- Provides source references, time convention, travel-time parameters, and
  scoring weights.

`data/depots.csv`

- `depot_id`, `depot_name`: identifier and label for each depot.
- `x_coord`, `y_coord`: anonymized planning coordinates.
- `starting_classic_bikes`, `starting_ebikes`: starting bike stock available at
  the depot.
- `ending_classic_min`, `ending_ebikes_min`: minimum stock that must remain at
  the depot after accounting for net vehicle deliveries.

`data/vehicles.csv`

- `vehicle_id`: truck identifier.
- `depot_id`: depot where the vehicle starts and ends.
- `capacity_bikes`: maximum total bike load.
- `ebike_capacity`: maximum number of e-bikes that can be carried.
- `initial_classic_load`, `initial_ebike_load`: load on the truck at the start
  of the shift.
- `shift_start_minute`, `shift_end_minute`: allowed route time window.
- `max_station_stops`: maximum number of station stops on the route.
- `home_zone`: operating geography note.
- `fixed_dispatch_cost`, `travel_cost_per_minute`: cost parameters used in the
  objective.

`data/stations.csv`

- `station_id`, `station_name`: anonymized station identifier and label.
- `neighborhood`: neighborhood group used for aggregate guardrail constraints.
- `x_coord`, `y_coord`: anonymized planning coordinates.
- `dock_capacity`: total physical capacity shared by classic bikes and e-bikes.
- `initial_classic_bikes`, `initial_ebikes`: station inventory before
  rebalancing.
- `target_classic_min`, `target_classic_max`, `target_ebike_min`,
  `target_ebike_max`: desired final inventory bands.
- `early_classic_min`, `early_ebike_min`: first-wave inventory requirements.
- `priority_classic`, `priority_ebike`: weights for residual imbalance
  penalties.
- `allowed_classic_direction`, `allowed_ebike_direction`: allowed movement
  direction for each bike type.
- `curbside_start_minute`, `curbside_end_minute`: station service access
  window.
- `service_fixed_minutes`, `service_minutes_per_classic`,
  `service_minutes_per_ebike`: service-time parameters.
- `min_transfer_if_visited`: minimum total absolute transfer required when the
  station is visited.
- `max_visits`: maximum number of visits allowed across all trucks.
- `first_wave_delivery_required`, `first_wave_end_minute`: early-service rule.
- `notes`: operational explanation.

`data/curbside_conflicts.csv`

- `conflict_group`: shared curb or shared curb-crew group.
- `station_id`: station included in the conflict group.
- `note`: operational explanation.

`data/neighborhood_targets.csv`

- `neighborhood`: station group.
- `min_total_classic`, `max_total_classic`: final classic-bike inventory
  guardrail.
- `min_total_ebikes`, `max_total_ebikes`: final e-bike inventory guardrail.
- `note`: operational explanation.


## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the
  rebalancing notes and how your optimization approach handles them.
- `solve.py`: the script used to create the truck plan.
- `solution.csv`: the submitted truck stop plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

Submit one row for each station stop:

```csv
vehicle_id,stop_sequence,station_id,arrival_minute,departure_minute,classic_delta,ebike_delta
V1,1,S002,42,52,-12,-2
V1,2,S001,69,84,8,4
```

Use one row for each station stop. Do not include depot rows. Sort stops for
each vehicle using positive integer `stop_sequence` values starting at 1.

`classic_delta` and `ebike_delta` are from the station's point of view:

- positive means the truck delivers bikes to the station,
- negative means the truck picks bikes up from the station.

At least one of the two deltas must be nonzero on every submitted stop.

Times are minutes after midnight.



# Routing Formulation Patterns

## Contents

1. Compact formulation selection
2. Depot modeling
3. Connectivity alternatives
4. Time-window details
5. Pickup-delivery and ride time
6. Multi-depot and heterogeneous fleet
7. Split delivery and backhauls
8. Compartments and multidimensional capacity
9. Electric and fuel-constrained routing
10. Synchronization and team service
11. Route-based formulations
12. Dynamic and rolling-horizon routing

## 1. Compact formulation selection

### Vehicle-indexed arc model

Use `x[k,i,j]` when individual vehicle attributes or explicit route ownership
matter. This is the safest general benchmark formulation but can be large:
`O(|K||A|)` binary variables.

Strengthen it by:

- creating only vehicle-feasible arcs;
- fixing impossible first and last visits;
- using per-vehicle time and resource bounds;
- aggregating interchangeable vehicles only when output reconstruction remains
  unambiguous.

### Two-index CVRP

Use `x[i,j]` for identical vehicles. Common degree rows are:

```text
sum_i x[i,j] = 1
sum_j x[i,j] = 1
sum_j x[depot,j] = number_of_routes
sum_i x[i,depot] = number_of_routes
```

These rows need connectivity/subtour constraints. If the number of routes is
optional, introduce it explicitly or derive it from depot arcs.

### Single-commodity flow connectivity

Let `f[i,j]` represent a fictitious commodity consumed at customers:

```text
0 <= f[i,j] <= (n-1) x[i,j]
sum_i f[i,j] - sum_h f[j,h] = 1          each customer consumes one
```

This is usually stronger than basic MTZ and works for zero physical demand.

### Load-based connectivity

For positive delivery demand, cumulative delivered load can eliminate
subtours. It does not automatically work with:

- zero-demand customers;
- pickups that reduce or increase load under a different convention;
- state resets;
- split deliveries.

Add dedicated connectivity when those features exist.

## 2. Depot modeling

Duplicate the depot into `start_k` and `end_k` when:

- time must progress without returning to the same timestamp;
- open routes are possible;
- current vehicle locations differ in replanning;
- start and terminal state differ.

Avoid a single depot-time variable with constraints around a positive-time
cycle; it can make every used route infeasible.

For optional vehicle use:

```text
sum_j x[k,start_k,j] = use[k]
sum_i x[k,i,end_k] = use[k]
```

Do not force `start_k -> end_k` unless an empty route is a required exported
object.

## 3. Connectivity alternatives

### MTZ/order

For customer order `u[i]`:

```text
u[j] >= u[i] + 1 - n(1-x[i,j])
```

Simple but weak. Tighten bounds and apply only to relevant customer arcs.

### Time propagation

Positive travel plus service can eliminate cycles:

```text
t[j] >= t[i] + service[i] + travel[i,j] - M(1-x[i,j])
```

Do not rely on it if a selected cycle can have zero total duration.

### Lazy connectivity cuts

When callback support is reliable, detect disconnected incumbent components and
add cuts. Test callback behavior in the actual PySCIPOpt/SCIP version before
depending on it in a benchmark.

### Set partitioning

Every column is already connected and route-feasible. The master only chooses
routes, but generating all feasible routes is usually impossible.

## 4. Time-window details

Define:

- `a_i`: earliest service start;
- `b_i`: latest service start;
- `s_i`: service duration;
- `tau_ij`: travel time;
- `t_ki`: service-start time.

Use:

```text
t_kj >= t_ki + s_i + tau_ij - M_ij(1-x_kij)
```

Arc feasibility test:

```text
a_i + s_i + tau_ij <= b_j
```

This test is necessary but not sufficient when vehicle start times and
predecessor chains matter.

For completion windows, replace service-start bounds with completion
expressions. Do not mix the two conventions.

Soft windows:

```text
early_i >= a_i - t_i
late_i  >= t_i - b_i
```

Activate deviations only for served optional customers.

Route duration should use the actual terminal arrival minus route start, not
only summed travel when waiting and service count toward duty.

## 5. Pickup-delivery and ride time

For request `r` with pickup `p(r)` and delivery `d(r)`:

```text
visit[k,p(r)] = visit[k,d(r)]              same vehicle
t[k,d(r)] >= t[k,p(r)] + service[p(r)] + minimum_travel
t[k,d(r)] - t[k,p(r)] <= max_ride_time[r]
```

The direct minimum-travel term is only a lower bound. Arc-by-arc time
propagation determines actual route timing.

If requests are optional, introduce `accept[r]` and link both visits to it.

For simultaneous pickups and deliveries at one customer, propagate net load
and separately verify whether delivery inventory must be available before the
pickup frees capacity.

## 6. Multi-depot and heterogeneous fleet

Options:

- fixed vehicle-to-depot assignment;
- depot assignment binary plus route-end links;
- depot-specific route variables in a set-partitioning master.

For vehicle type `q`, include:

- count available;
- fixed cost;
- capacity vector;
- compatible customers;
- cost and time matrix;
- shift and depot.

If vehicles of the same type are interchangeable, impose use ordering:

```text
use[k] >= use[k+1]
```

Do not impose this across vehicles with different fixed commitments.

## 7. Split delivery and backhauls

### Split delivery

Replace exactly-once visit with delivered quantities:

```text
sum_k delivered[k,i] = demand[i]
delivered[k,i] <= demand[i] visit[k,i]
```

Limit visits if required. The route validator must aggregate deliveries across
vehicles and reject excess or missing quantity.

### Backhauls

If all linehauls must precede all backhauls, use:

- route phase state;
- order constraints;
- forbidden arcs from backhaul nodes to linehaul nodes.

Do not model this only as signed load; capacity feasibility does not enforce
the required visit order.

## 8. Compartments and multidimensional capacity

For resource dimension `r`:

```text
load[k,i,r] <= capacity[k,r]
```

When compartments are assignable, include assignment binaries and avoid
counting the same compartment capacity for incompatible products.

For tanker routing, account for:

- indivisible compartments;
- product compatibility;
- compartment residual inventory;
- unload sequence;
- route-level product availability;
- customer tank capacity.

An aggregate vehicle-capacity row is only a relaxation.

## 9. Electric and fuel-constrained routing

State-of-charge propagation:

```text
soc[k,j] <= soc[k,i] - consumption[k,i,j] + charge[k,j]
             + M(1-x[k,i,j])
```

Use both lower and upper propagation bounds when equality matters.

Charging duration may be:

- linear in energy;
- piecewise linear;
- fixed-duration swap;
- station- and time-dependent.

Model station capacity or visit conflicts when stated. Validate state after
every travel and charging event.

## 10. Synchronization and team service

For two vehicles serving one job together:

- create assignment/team variables;
- enforce required team size and skill mix;
- synchronize service start times within tolerance;
- ensure each route can reach the synchronized event.

Avoid pairwise equality between all eligible vehicles; activate synchronization
only for selected participants.

## 11. Route-based formulations

For route set `R`, incidence `a_ir`, route cost `c_r`:

```text
minimize sum_r c_r lambda_r
sum_r a_ir lambda_r = 1                    mandatory customer i
sum_r depot_or_type_kr lambda_r <= fleet_k
lambda_r binary
```

For optional requests, use coverage or acceptance variables. For split
delivery, route columns need delivered quantities, not only binary incidence.

Pricing for VRPTW is a resource-constrained shortest path. Resources can include
time, load, pickup state, ride time, elementarity, energy, and duty.

## 12. Dynamic and rolling-horizon routing

At replanning time `now`, create a new problem with:

- vehicle start node/state equal to current observed state;
- completed requests removed but retained in audit history;
- in-progress request commitments fixed;
- frozen near-term visits fixed;
- future visits reoptimizable;
- new/canceled requests reflected;
- change penalty measured against the previous plan.

Avoid penalizing unavoidable changes caused by the disruption itself. Validate
the new suffix together with the frozen prefix as one continuous route.

# Routing Heuristics and Validation

## Contents

1. Feasible construction
2. Local search neighborhoods
3. LNS and ALNS
4. Matheuristics
5. Feasibility-first repair
6. Route extraction
7. Independent route replay
8. Objective recomputation
9. Benchmark logging

## 1. Feasible construction

Build an incumbent before spending the solve budget on proof.

### Cheapest feasible insertion

For each unserved request:

1. enumerate allowed vehicle and insertion positions;
2. compute travel-cost delta;
3. replay only affected capacity, time, pairing, and state suffix;
4. retain feasible insertions;
5. choose by cost, regret, urgency, or scarcity.

Regret insertion is often stronger than pure cheapest insertion:

```text
regret(request) = second_best_cost - best_cost
```

Prioritize requests with few feasible placements or tight windows.

### Savings

Start with singleton routes and merge route ends using:

```text
savings(i,j) = cost(depot,i) + cost(depot,j) - cost(i,j)
```

Accept a merge only after replaying all route rules. Savings alone does not
handle time windows, pickup pairs, compartments, or heterogeneous eligibility.

### Sweep

Useful for geometric capacitated routing, but do not require coordinates when
only a cost matrix is provided. Angle-based clustering is a construction
heuristic, not a proof-quality model.

## 2. Local search neighborhoods

Implement moves on route sequences and validate the affected routes:

- relocate one request;
- relocate a pickup-delivery pair;
- swap customers or request pairs;
- 2-opt within one route;
- 2-opt* between routes;
- cross-exchange route segments;
- change vehicle or depot;
- split or merge routes;
- change charging/refueling stop;
- adjust delivered quantity for split delivery.

For asymmetric travel, reversing a segment changes every internal arc cost and
may violate directed feasibility. Do not use symmetric 2-opt deltas.

Use delta evaluation for speed, then periodically recompute full feasibility
and objective to detect drift.

## 3. LNS and ALNS

Destroy operators:

- random requests;
- related/spatial requests;
- worst-cost requests;
- tight-window requests;
- whole route;
- vehicle or depot cluster;
- request pairs;
- state-critical charging or replenishment events.

Repair operators:

- cheapest feasible insertion;
- regret-2 or regret-3 insertion;
- time-oriented insertion;
- resource-scarcity insertion;
- exact restricted MIP repair.

Adaptive weights are optional. A simple deterministic operator schedule is
often more robust under short benchmark limits.

Always preserve frozen prefixes and completed events.

## 4. Matheuristics

Useful restricted models:

- fix all but selected routes;
- release customers near overloaded or expensive routes;
- optimize a route-pool set-partitioning model;
- solve a large assignment plus route-order subproblem;
- relax vehicle assignment but keep route sequence;
- fix accepted requests and optimize timing/state;
- use local branching around an incumbent.

Give the restricted model a fraction of the total time budget and keep the best
validated incumbent across attempts.

## 5. Feasibility-first repair

Repair in an order that avoids cycling:

1. malformed/disconnected route;
2. duplicate or missing mandatory service;
3. vehicle/customer incompatibility;
4. pickup-delivery pairing and precedence;
5. capacity and compartments;
6. hard time windows and duty;
7. charging/refueling/state;
8. synchronization;
9. soft penalties and objective improvement.

If no repair exists, reject optional requests only when the model permits it
and charge the specified penalty.

## 6. Route extraction

Given selected arcs for one vehicle:

```text
successor[i] = unique j with x[k,i,j] selected
```

Reject:

- two selected successors;
- two selected predecessors;
- a selected customer arc disconnected from the start;
- a cycle not containing the route end;
- early termination;
- repeated nodes when repeats are forbidden.

When repeated station/depot visits are allowed, node identity alone is not
enough. Export event indices or copies so the route remains unambiguous.

## 7. Independent route replay

Replay from source data and exported rows.

For each vehicle initialize:

- current location;
- clock;
- load/resource vector;
- battery/fuel;
- duty and break state;
- onboard pickup requests;
- compartment/product state.

For each next event:

1. verify the arc exists and vehicle may use it;
2. add travel time and cost;
3. update energy/fuel and reject negative state;
4. wait until the earliest allowed service time;
5. reject hard-window lateness;
6. perform pickup/delivery/service;
7. update load, compartments, and onboard requests;
8. add service, charging, break, or reset time;
9. verify all bounds;
10. record objective components.

At route end verify:

- permitted terminal;
- no onboard request remains;
- terminal state requirement;
- duty/distance/stops limit;
- all selected events were replayed.

Across routes verify global coverage, fleet counts, synchronized events, and
shared resources.

## 8. Objective recomputation

Recompute exactly the terms declared by the task:

- fixed vehicle cost;
- distance or arc cost;
- travel and service labor;
- overtime;
- waiting;
- early/late service;
- rejected requests;
- split-delivery handling;
- charging/refueling;
- depot or vehicle change;
- disruption from previous plan;
- risk or service penalties.

Do not round intermediate terms. Apply output rounding only at the final schema
boundary.

Compare the recomputed value with SCIP's objective using a task-appropriate
tolerance. A mismatch usually indicates extraction, convention, or omitted
penalty errors.

## 9. Benchmark logging

Record:

- preprocessing counts and removed arcs;
- construction heuristic objective and validation;
- each SCIP or matheuristic attempt;
- status, time, incumbent, bound, and gap;
- route count and rejected optional requests;
- evaluator command and result;
- final objective recomputation.

Avoid route maps and verbose solver dumps. Keep the log compact and auditable.

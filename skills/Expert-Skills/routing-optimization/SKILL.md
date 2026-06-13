---
name: routing-optimization
description: Formulate, solve, improve, export, and independently validate vehicle-routing and dispatch models with PySCIPOpt. Use for TSP, CVRP, VRPTW, pickup-and-delivery, dial-a-ride, multi-depot and heterogeneous fleets, split deliveries, backhauls, compartments, charging or refueling, route-dependent state, rolling replanning, home-healthcare routing, service technicians, evacuation, maritime or multimodal routing, and other tasks where ordered visits must form feasible routes.
---

# Routing Optimization

## Purpose

Turn routing requirements into executable routes, not only an objective value.
Choose a formulation and solution strategy that match the instance scale,
side constraints, evaluator schema, and available solve time.

Run [scripts/cvrptw_pyscipopt.py](scripts/cvrptw_pyscipopt.py) for a tested
PySCIPOpt CVRPTW example with:

- sparse feasible arcs;
- optional vehicle use;
- customer coverage and vehicle flow;
- time propagation with data-derived bounds;
- cumulative load propagation;
- route extraction;
- independent route replay;
- objective recomputation;
- SCIP time-limit and relative-gap handling.

Read [references/formulation-patterns.md](references/formulation-patterns.md)
when selecting or implementing compact, route-based, time-indexed,
pickup-delivery, multi-depot, compartment, charging, or rolling-horizon models.

Read
[references/heuristics-and-validation.md](references/heuristics-and-validation.md)
when building an incumbent, local search, LNS/ALNS, repair procedure, route
exporter, or independent validator.

## Runtime contract

In an ORAgentBench task:

1. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`.
2. Write the complete mathematical model to `/app/submissions/model.md`.
3. Implement `/app/submissions/solve.py` with PySCIPOpt.
4. Read `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` and never exceed it.
5. Set SCIP relative gap to `0.0005` unless the task specifies another value.
6. Write the task-specific solution artifact under `/app/submissions/`.
7. Write `/app/submissions/solve_log.md` with solve attempts, status, incumbent,
   bound, gap, objective components, and validation results.
8. Run the provided public evaluator or checker when available.

Do not replace this contract with a generic `solve()` that only returns an
objective value. The deliverable is the evaluator-accepted route artifact.

## Dependency boundary

- Use PySCIPOpt for exact or restricted MIP models.
- Use Python, NumPy, SciPy, pandas, or NetworkX only when already available and
  useful for preprocessing or graph operations.
- Do not import OR-Tools, PuLP, CBC, `pyvrp`, commercial routing APIs, mapping
  services, or plotting libraries unless the task environment explicitly
  provides and permits them.
- Do not install packages or access internet routing services during a
  benchmark solve.
- Do not generate route maps, charts, or animations. Export auditable rows and
  validation summaries instead.

## Initial assessment

### Identify the exact routing family

Determine which features are present:

- one route or multiple vehicles;
- one depot, multiple depots, or open routes;
- homogeneous or heterogeneous capacity, cost, speed, and eligibility;
- mandatory or optional customers;
- hard or soft time windows;
- service durations and waiting;
- pickups, deliveries, paired requests, or simultaneous pickup-delivery;
- split deliveries or exactly one visit;
- linehaul-before-backhaul restrictions;
- compartments, incompatibilities, or product mixing;
- maximum duration, distance, stops, duty, ride time, or driving time;
- breaks, shifts, calendars, charging, refueling, replenishment, or reset;
- precedence, synchronization, team visits, or transfer nodes;
- dynamic requests, frozen route prefixes, and replanning penalties.

Do not call every ordered-service problem a CVRP. Its state and sequence rules
usually determine the correct formulation.

### Inspect the data

Record:

- customer and vehicle counts;
- number and density of feasible arcs;
- depot representation;
- distance and travel-time asymmetry;
- demand signs and units;
- capacity dimensions;
- time horizon and window tightness;
- eligibility density;
- request pairs;
- fixed commitments or incumbent routes;
- output precision and schema.

Reject infeasible arcs before creating variables. Typical filters include:

- vehicle cannot serve the customer;
- travel cannot fit between two hard windows;
- combined demand can never fit;
- required precedence would be violated;
- depot, direction, road, mode, or compartment rule forbids the arc.

## Choose the formulation deliberately

### Vehicle-indexed arc formulation

Use binary `x[k,i,j]` when:

- the fleet is modest;
- vehicle-specific costs or constraints matter;
- the output needs explicit vehicle routes;
- side constraints are easier to propagate per vehicle.

Core rows:

```text
sum_k sum_i x[k,i,j] = 1                         visit customer j once
sum_j x[k,start_k,j] = use[k]                    vehicle departure
sum_i x[k,i,end_k] = use[k]                      vehicle return/end
sum_i x[k,i,h] = sum_j x[k,h,j]                  vehicle flow at customer h
```

Do not create customer self-loops. Duplicate start and end depots when that
simplifies time and state propagation.

### Two-index compact formulation

Use `x[i,j]` only when vehicles are interchangeable and vehicle identity is not
needed in side constraints or output reconstruction. Add a valid subtour
elimination mechanism:

- capacity/order variables;
- single-commodity flow;
- multi-commodity flow;
- lazy connectivity cuts if supported and tested.

MTZ is easy but can be weak. Do not choose it automatically for a large dense
instance.

### Route-based set partitioning

Use route variables when:

- each column is a complete feasible route;
- route feasibility is expensive but self-contained;
- a compact arc model is too weak;
- feasible routes can be generated or priced.

Combine this skill with `column-generation` for restricted-master and pricing
workflows. Do not claim exact branch-and-price unless branching is integrated
with pricing at every search node.

### Time-indexed or state-space formulations

Use only when discretization is natural and the resulting state space is
manageable. Avoid fine-grained time-expanded routing models that create
millions of variables without exploiting special structure.

## Core routing semantics

### Coverage

Decide whether each request is:

- mandatory exactly once;
- optional with reward or rejection penalty;
- splittable across visits;
- visitable at most once;
- visitable by one vehicle but with multiple service actions.

Do not use `>= 1` when duplicate service changes cost, capacity, or evaluator
semantics.

### Depot and vehicle use

Link all route activity to `use[k]`. Charge a fixed vehicle cost exactly once.
For optional vehicles, permit no route without accidentally forcing a
depot-to-depot arc unless the output schema expects it.

For multi-depot fleets, either:

- assign each vehicle a fixed start and end depot; or
- model depot assignment explicitly and link both route ends to it.

Do not allow a vehicle to depart one depot and return to another unless open
or inter-depot routes are permitted.

### Subtour elimination

Flow balance alone allows disconnected cycles. Eliminate them using a state
that strictly progresses along used customer arcs, such as:

- cumulative load for positive delivery demands;
- service start time when every used arc consumes positive time;
- visit order;
- explicit connectivity flow;
- route cuts.

Zero-demand nodes, zero-time arcs, pickup-delivery loads, and reset operations
can invalidate a naive progression argument. Add a dedicated connectivity
mechanism when progression is not guaranteed.

### Capacity and load

Clarify load meaning:

- load on arrival;
- load after service;
- remaining delivery inventory;
- cumulative delivered quantity;
- separate commodity or compartment loads.

Write the convention in `model.md` and replay the same convention in the
validator.

For delivery-only CVRP with load after service:

```text
q[k,j] >= q[k,i] + demand[j] - M_load (1-x[k,i,j])
demand[j] visit[k,j] <= q[k,j] <= Q[k] visit[k,j]
```

For mixed pickups and deliveries, allow load to rise and fall and enforce both
lower and upper propagation bounds. Do not use monotone CVRP load equations.

### Time windows

Choose whether `t[k,i]` is arrival, service start, or departure time.

For service-start time:

```text
t[k,j] >= t[k,i] + service[i] + travel[k,i,j]
          - M_time[k,i,j] (1-x[k,i,j])
earliest[i] <= t[k,i] <= latest[i]                if visited
```

Waiting is represented by slack in the inequality. Use equality only when
waiting is forbidden.

Derive arc-specific `M_time` from time bounds:

```text
M_time[k,i,j] =
    max(0, latest[i] + service[i] + travel[k,i,j] - earliest[j])
```

If unvisited-node time variables exist, either bound them harmlessly or link
them to visit variables. Be consistent about depot opening and closing times.

### Soft windows and service quality

Use nonnegative earliness/tardiness variables only for windows declared soft.
Keep hard and soft windows separate. Penalize deviations once and use the
correct service-start or completion timestamp.

### Pickup and delivery

For every request pair:

- serve pickup and delivery by the same vehicle;
- visit pickup before delivery;
- propagate signed load correctly;
- enforce ride-time or maximum elapsed-time limits when present;
- keep request acceptance linked to both visits.

Position variables alone can enforce precedence, but time variables are
usually needed when travel, service, and ride-time rules matter.

### Heterogeneous fleet

Create variables only for eligible `(vehicle, node, arc)` combinations.
Represent vehicle-specific:

- capacity;
- fixed and distance cost;
- speed or travel time;
- depot;
- skill, mode, refrigeration, accessibility, or equipment;
- route duration and shift.

Avoid a large penalty cost as a substitute for hard ineligibility.

### Compartments and multiple resources

Track each constrained resource separately. Aggregate capacity is insufficient
when products are incompatible or compartments have fixed capacities.

Link:

- customer-product quantity;
- compartment assignment;
- compartment capacity;
- product compatibility;
- route visit and delivered quantity.

Replay compartment state at each stop if loading/unloading order matters.

### Charging, refueling, and reset state

Define state before or after each event and model:

- consumption on travel arcs;
- replenishment amount and duration;
- station eligibility and capacity;
- state bounds;
- initial and terminal state;
- nonlinear charging approximations if required.

Do not merely check total route distance against range when intermediate
charging is allowed or required.

## Preprocessing and strengthening

- Remove impossible vehicle-customer and arc combinations.
- Compute connected components and reachability to detect stranded customers.
- Tighten time bounds with forward and backward propagation.
- Tighten route duration and load bounds.
- Use vehicle or depot symmetry breaking only when vehicles are truly
  interchangeable.
- Add capacity cuts, rounded-capacity bounds, incompatibility cuts, precedence
  cuts, or clique constraints when they are valid and useful.
- Start with a reduced candidate graph only if a repair path can add omitted
  arcs when needed.
- Validate that preprocessing never removes an arc used by mandatory fixed
  commitments.

## Solve strategy

### Small and medium instances

1. Build a sparse strong MIP.
2. Set time and gap limits.
3. Add a simple feasible incumbent when available.
4. Solve and retain any valid incumbent.
5. Export routes.
6. Replay every route independently.
7. Run the evaluator.

### Large or highly constrained instances

1. Construct a feasible solution using insertion or savings.
2. Repair capacity, time, pairing, and resource violations.
3. Improve using feasible local search or LNS.
4. Use the incumbent in a restricted PySCIPOpt model.
5. Fix frozen decisions and optimize the remaining neighborhood.
6. Expand neighborhoods only when validation remains stable.

Use `metaheuristic-optimization` for detailed LNS/ALNS design and
`column-generation` when routes are generated as columns.

### Dynamic replanning

Separate:

- completed events;
- in-progress commitments;
- frozen route prefix;
- current vehicle state and location;
- newly available requests;
- cancelable future decisions;
- disruption and change penalties.

Initialize each vehicle from its current state, not the original depot. Never
reoptimize completed service or violate a frozen commitment.

## PySCIPOpt execution

At minimum:

```python
import os
from pyscipopt import Model

time_limit = float(os.environ.get("ORCLAW_SOLVE_TIME_LIMIT_SECONDS", "300"))
gap = float(os.environ.get("ORCLAW_SCIP_GAP", "0.0005"))

model.setParam("limits/time", time_limit)
model.setParam("limits/gap", gap)
model.setParam("display/verblevel", 0)
model.optimize()

status = str(model.getStatus())
if model.getNSols() == 0:
    raise RuntimeError(f"no incumbent: status={status}")
```

Do not call a time-limit incumbent optimal. Record status, incumbent,
dual bound, and gap separately.

## Route extraction

Never export raw arc variables without reconstructing routes.

For each used vehicle:

1. start at its current start/depot node;
2. follow the unique selected outgoing arc;
3. reject multiple successors;
4. reject repeated customer visits unless allowed;
5. stop only at the permitted end node;
6. reject disconnected selected arcs not reached from the start;
7. attach quantities, service times, state, and resource values required by
   the schema.

Use a tolerance such as `value > 0.5` only for binary route decisions.

## Independent validation

Validate from exported route rows, not solver expressions.

Check:

- every mandatory request is covered exactly as required;
- no unauthorized customer or arc appears;
- route starts and ends are valid;
- each route is continuous;
- vehicle and customer eligibility;
- capacity and every compartment/resource after every event;
- travel, service, waiting, and hard/soft windows;
- pickup before delivery and same-vehicle pairing;
- ride time, duty, stops, distance, and duration;
- charging/refueling/reset state;
- synchronization and precedence;
- frozen decisions in replanning;
- objective components and penalties;
- output precision, identifiers, and schema.

Then run the public evaluator. Solver feasibility is not a substitute for
artifact validation.

## Common failure modes

- A disconnected cycle satisfies customer flow.
- One-index depot variables merge several routes into one walk.
- Load represents arrival in the model but departure in the checker.
- Time propagation omits service duration.
- Waiting is accidentally forbidden.
- Time big-M is too small or an arbitrary huge constant.
- Pickup and delivery are assigned to different vehicles.
- Signed demand propagation exceeds capacity between paired stops.
- A route uses a filtered or nonexistent arc.
- Unused vehicles are forced to travel.
- Symmetric vehicles create avoidable search.
- Soft-window penalties are counted per arc instead of per customer.
- Route extraction silently ignores disconnected selected arcs.
- The objective is read from SCIP but not recomputed from exported routes.
- A good incumbent is discarded because optimality was not proven.

## Completion checklist

- `model.md` defines route, time, load, and state conventions.
- Variables exist only for feasible combinations.
- Coverage, depot, flow, connectivity, capacity, time, and variant-specific
  rules are complete.
- Time and load bounds are data-derived.
- SCIP time and gap limits are set.
- A valid incumbent is handled independently of proof status.
- Routes are reconstructed deterministically.
- Exported routes pass independent replay.
- Objective is recomputed from the exported artifact.
- The public evaluator passes.
- `solve_log.md` records status, objective, bound, gap, and validation.

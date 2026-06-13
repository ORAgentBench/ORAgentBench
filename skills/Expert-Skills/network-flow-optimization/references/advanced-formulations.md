# Advanced Network Flow Formulations

## Contents

1. Lower-bounded circulation feasibility
2. Multiple sources and sinks
3. Shared undirected capacity
4. Unsplittable flow
5. Path-based formulations
6. Fixed-charge and capacity expansion
7. Time-expanded networks
8. Inventory and repositioning networks
9. Survivability and disruption
10. Decomposition

## 1. Lower-bounded circulation feasibility

For each arc `a=(i,j)` with lower bound `l[a]`, replace:

```text
x[a] = l[a] + y[a]
```

Residual capacity is `u[a]-l[a]`. Starting from zero external balances, compute:

```text
imbalance[n] =
    sum_{a into n} l[a] - sum_{a out of n} l[a]
```

To find a feasible circulation:

- if `imbalance[n] > 0`, the lower bounds deliver excess into `n`; connect
  `n -> super_sink` with that capacity;
- if `imbalance[n] < 0`, the lower bounds require additional inflow to `n`;
  connect `super_source -> n` with `-imbalance[n]`;
- solve max flow from super-source to super-sink;
- feasibility requires saturating every super-source arc.

Different texts define imbalance with opposite signs. Verify the construction
on one arc before implementation.

For an `s-t` flow with required amount, add a return arc `t -> s` under the
standard circulation transformation.

## 2. Multiple sources and sinks

Direct balances are usually clearest:

```text
outflow(n) - inflow(n) = supply[n]
```

Super-node transformations are useful with algorithms requiring one source and
sink. Give source connectors their real supply capacities and sink connectors
their demand capacities.

For optional served demand, use delivery variables and penalties rather than
forcing all super-sink arcs to saturate.

## 3. Shared undirected capacity

If physical edge `{i,j}` has one capacity shared by both directions:

```text
sum_k f[k,i,j] + sum_k f[k,j,i] <= capacity[{i,j}]
```

If counterflow can be canceled without changing feasibility or cost, postprocess
or formulate net flow carefully. If direction choice has setup cost, use
direction binaries and exclusivity.

Do not create two full-capacity directed arcs unless the physical system truly
supports capacity independently by direction.

## 4. Unsplittable flow

For commodity `k` requiring one path, use binary arc decisions `z[k,a]`:

```text
outflow_z - inflow_z =
    1 at source
   -1 at sink
    0 otherwise

flow[k,a] = demand[k] z[k,a]
sum_k demand[k] z[k,a] <= capacity[a]
```

Flow balance can still admit an extra disconnected cycle. Positive arc costs
usually discourage it, but hard validity should use path extraction and reject
extra selected arcs. Add ordering/connectivity constraints if zero or negative
costs make cycles attractive.

For optional commodities, multiply source/sink balance by `accept[k]`.

## 5. Path-based formulations

Given candidate paths `P_k`:

```text
sum_{p in P_k} lambda[k,p] = 1             unsplittable
sum_{p in P_k} lambda[k,p] = demand[k]     path-flow quantity
sum_{k,p: a in p} usage[k,p,a] lambda[k,p] <= capacity[a]
```

Use binary `lambda` for one selected path, continuous for splittable path flow.

Advantages:

- path validity is explicit;
- complex path-level rules can be prevalidated;
- output is natural.

Disadvantages:

- path count is exponential;
- candidate path generation may miss the optimum;
- shared-capacity coupling remains difficult.

Use column generation when exact pricing is possible.

## 6. Fixed-charge and capacity expansion

Base activation:

```text
flow[a] <= capacity[a] y[a]
```

Discrete expansion options:

```text
capacity_used[a] <= base[a] y[a] + sum_q increment[a,q] z[a,q]
sum_q z[a,q] <= 1 or as specified
```

Avoid charging both base activation and mutually exclusive option costs
incorrectly.

Continuous expansion:

```text
flow[a] <= base[a] y[a] + expansion[a]
expansion[a] <= expansion_max[a] y[a]
```

When expansion itself activates the arc, one binary link may suffice.

For node facilities, link incident arcs to node opening:

```text
y[i,j] <= open[i]
y[i,j] <= open[j]                         when both ends must operate
```

## 7. Time-expanded networks

State node `(i,t)` represents quantity available at location `i` and time `t`.

Movement arc:

```text
(i,t) -> (j,t+travel_time[i,j])
```

Holdover arc:

```text
(i,t) -> (i,t+1)
```

Service/processing arcs may change product, state, cost, or capacity.

Important choices:

- whether events occur at period start or end;
- whether demand consumes before or after arrivals;
- whether storage capacity constrains node inventory or holdover flow;
- whether travel occupies shared resources across several periods;
- terminal inventory/supply treatment.

Avoid rounding durations without documenting the feasibility effect.

## 8. Inventory and repositioning networks

Inventory flow is naturally represented by holdover arcs. Empty vehicle,
container, bike, battery, or equipment repositioning can use:

- loaded movement arcs;
- empty movement arcs;
- inventory holdover;
- demand-service arcs;
- acquisition/disposal arcs.

Balance every physical unit across time. If loaded service creates an empty unit
at destination later, place that return on the correct future state node.

For fleet conservation, initial stock plus acquisitions must equal final stock
plus disposals across the full horizon.

## 9. Survivability and disruption

Requirements may include:

- two edge-disjoint paths;
- node-disjoint backup;
- capacity under each failure scenario;
- expected or worst-case flow;
- recovery investment.

Disjoint paths can use arc or node capacity rows. For scenario operation, share
first-stage design variables and use scenario-specific flows.

Do not sum scenario flows into one physical-capacity row unless scenarios occur
simultaneously.

For many failure scenarios, consider cut generation or delayed scenario
addition.

## 10. Decomposition

### Benders

Master:

- activate/build arcs or facilities;
- choose capacity investments.

Subproblem:

- route operational flow for fixed design.

Use feasibility cuts when design disconnects mandatory supply/demand and
optimality cuts for operational cost.

### Lagrangian relaxation

Relax shared capacities with multipliers, producing commodity-specific shortest
path or min-cost flow subproblems. Use for bounds and heuristics; multiplier
updates alone do not guarantee a feasible primal solution.

### Column generation

Use path columns and shared-capacity master rows. Pricing is usually a shortest
path with reduced arc costs, possibly resource constrained.

### Temporal decomposition

Rolling horizons must carry terminal inventory, in-transit flow, and fixed
decisions into the next window. A free terminal state can produce myopic,
infeasible continuation plans.

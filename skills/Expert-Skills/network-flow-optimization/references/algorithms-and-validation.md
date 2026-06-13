# Network Algorithms and Validation

## Contents

1. Solver selection
2. Graph preprocessing
3. Negative costs and cycles
4. Flow decomposition
5. Path validation
6. Numerical tolerances
7. Objective recomputation
8. Benchmark logging

## 1. Solver selection

Use a graph algorithm when the problem exactly matches:

- BFS for unweighted shortest path;
- Dijkstra for nonnegative arc lengths;
- Bellman-Ford for negative lengths without negative cycles;
- max-flow/min-cut algorithms for single-commodity capacitated flow;
- network simplex or successive shortest path for supported min-cost flow.

Use PySCIPOpt when the model includes:

- fixed charges;
- binary design;
- multiple commodities with shared capacities;
- unsplittable paths;
- logical or side constraints;
- time/scenario coupling;
- evaluator-specific integration.

NetworkX availability does not imply that every business variant maps to its
API. Validate direction, capacity, demand signs, and returned flow.

## 2. Graph preprocessing

For each commodity:

1. remove forbidden arcs;
2. compute nodes reachable from the source;
3. compute nodes that can reach the sink on the reversed graph;
4. retain the intersection;
5. reject the instance or permit shortage if the sink is unreachable.

For time-expanded networks, perform reachability in state space, including
release and deadline bounds.

Capacity screening:

- maximum possible commodity flow is bounded by source outgoing capacity,
  sink incoming capacity, and relevant cuts;
- shared capacity can be tightened by total demand that can use the arc;
- fixed-charge arcs with zero usable capacity can be removed.

## 3. Negative costs and cycles

Negative arcs are not automatically invalid. Negative-cost cycles can create:

- unbounded circulation when capacity is unlimited;
- artificial saturated cycles when capacity is finite;
- exported flow unrelated to serving demand.

Check:

- whether circulation is allowed;
- whether every arc has a finite capacity;
- whether the objective intends arbitrage or recovery credits;
- whether the checker permits cycle flow.

If cycles are irrelevant, decompose and remove zero-net circulations when this
does not change required decisions or fixed-charge costs.

Generalized gains greater than one can create amplification cycles even with
nonnegative costs.

## 4. Flow decomposition

For one commodity:

1. copy positive exported arc flows;
2. while source has positive outgoing residual flow:
3. find a source-sink path in positive-flow arcs;
4. subtract the minimum arc flow on the path;
5. record path and amount;
6. after no path remains, inspect residual cycles.

Residual cycles may be:

- valid circulation;
- cost-improving/required;
- numerical noise;
- a modeling or export bug.

For unsplittable flow, require exactly one path carrying the full demand and no
residual selected cycle.

## 5. Path validation

For every exported path:

- source and sink match the commodity;
- consecutive arcs exist;
- direction is correct;
- no forbidden node/arc is used;
- path is simple if required;
- length, latency, hops, risk, and resources satisfy limits;
- assigned amount matches commodity demand or split allocation.

Across paths:

- commodity delivery totals match;
- shared capacities include all commodities;
- opposite directions share capacity when required;
- activation and investment decisions are respected.

## 6. Numerical tolerances

Use separate tolerances for:

- row feasibility;
- exported nonzero flow;
- integer/binary classification;
- objective comparison.

Scale-aware example:

```text
tol = max(1e-8, 1e-8 * max(1, largest_relevant_quantity))
```

Do not discard a legitimate small flow merely because a global `1e-4`
threshold is convenient. Match output precision to the evaluator.

## 7. Objective recomputation

From exported decisions recompute:

- variable arc cost by commodity/period/scenario;
- fixed activation;
- capacity expansion;
- shortage or excess;
- holding/waiting;
- transfer or handling;
- risk, emissions, or service penalties;
- scenario weighting.

Charge fixed cost from the exported activation decision, not simply from
positive flow, when the schema permits an open but unused design.

Compare component totals and final objective with SCIP. Preserve full precision
until final output.

## 8. Benchmark logging

Record:

- original and retained node/arc/state counts;
- disconnected commodities or components;
- formulation type and sign convention;
- LP/MIP or graph algorithm used;
- each solve attempt's status, objective, bound, gap, and time;
- maximum node-balance residual;
- maximum capacity violation;
- path/cycle decomposition summary;
- objective component reconciliation;
- public evaluator command and result.

Prefer compact residual summaries to large flow dumps.

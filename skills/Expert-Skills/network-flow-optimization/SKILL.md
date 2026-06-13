---
name: network-flow-optimization
description: Formulate, solve, decompose, export, and independently validate network flow and network design models with PySCIPOpt or exact graph algorithms available in the runtime. Use for shortest path, maximum flow, minimum-cost flow, transportation, transshipment, circulation, lower-bounded flow, multi-source or multi-sink flow, multi-commodity routing, shared arc capacity, fixed-charge network design, bandwidth allocation, empty repositioning, evacuation, energy or water networks, and time-expanded networks.
---

# Network Flow Optimization

## Purpose

Exploit network structure without weakening or misinterpreting the business
rules. Distinguish a pure flow problem, which may have integral LP solutions,
from network design, unsplittable routing, scheduling, or stateful operations,
which require integer decisions or decomposition.

Run
[scripts/multicommodity_fixed_charge.py](scripts/multicommodity_fixed_charge.py)
for a tested PySCIPOpt example with:

- explicit sparse directed arcs;
- multiple commodities;
- source/sink balance;
- shared arc capacities;
- fixed-charge activation;
- SCIP time-limit and gap handling;
- independent balance and capacity residuals;
- objective recomputation.

Read
[references/advanced-formulations.md](references/advanced-formulations.md)
for lower bounds, circulations, multi-source/sink transformations,
time-expanded networks, path formulations, network design, unsplittable flow,
and decomposition.

Read [references/algorithms-and-validation.md](references/algorithms-and-validation.md)
for solver selection, graph algorithms, preprocessing, cycle handling,
flow/path decomposition, exported-artifact validation, and benchmark logging.

## Runtime contract

In an ORAgentBench task:

1. Read `/app/PROBLEM_STATEMENT.md` and all files under `/app/data/`.
2. Write `/app/submissions/model.md` before finalizing code.
3. Implement `/app/submissions/solve.py` with PySCIPOpt when a MIP is needed.
4. Use `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` and SCIP relative gap `0.0005`.
5. Write the exact task-specific solution file under `/app/submissions/`.
6. Write `/app/submissions/solve_log.md`.
7. Recompute node balances, capacities, and objective from the exported
   artifact.
8. Run the public evaluator or checker when available.

Do not return only a scalar flow value or objective when the evaluator expects
arc, path, allocation, investment, or period rows.

## Dependency boundary

- Use PySCIPOpt for integer, fixed-charge, multi-commodity, side-constrained, or
  benchmark-integrated models.
- Use NetworkX only for supported pure graph algorithms when the installed API
  matches the task and its output can be independently validated.
- Use NumPy, SciPy, pandas, and the standard library only when already
  available.
- Do not depend on PuLP, GLPK, CBC, OR-Tools, proprietary APIs, remote graph
  services, or plotting packages.
- Do not install packages or download network data during benchmark solving.
- Do not produce network diagrams. Export sparse arc/path tables and residual
  summaries.

## Initial assessment

### Classify the network problem

Identify whether the problem is:

- shortest path or k-shortest path;
- maximum flow or minimum cut;
- minimum-cost flow;
- transportation or assignment;
- transshipment;
- feasible circulation;
- lower- or upper-bounded flow;
- multi-source or multi-sink flow;
- multi-commodity flow;
- path allocation;
- fixed-charge network design;
- survivable or redundant network design;
- time-expanded movement or inventory flow;
- unsplittable connection routing;
- generalized flow with gains/losses;
- a routing problem whose decisions are ordered vehicle tours.

Use `routing-optimization` when individual vehicle routes, customer sequences,
time windows, pickup-delivery state, or route extraction dominate.

### Inspect scale and structure

Record:

- number of nodes, arcs, commodities, and periods;
- directed or undirected semantics;
- sparse or dense graph;
- arc capacities, lower bounds, costs, and fixed charges;
- node supply/demand convention;
- commodity-specific eligibility and costs;
- shared vs separate capacities;
- splittable vs unsplittable demand;
- time, scenario, resilience, or design dimensions;
- objective terms and output schema.

### Establish one sign convention

Recommended:

```text
b[n] > 0    node requires net outflow (supply)
b[n] < 0    node requires net inflow (demand)

sum_out x - sum_in x = b[n]
```

Write the convention in `model.md`. Do not switch signs between source,
sink, commodity, and validator equations.

## Sparse graph construction

Build an explicit arc set:

```python
arcs = [(i, j), ...]
flow = {
    (commodity, i, j): model.addVar(lb=0.0)
    for commodity in commodities
    for i, j in feasible_arcs[commodity]
}
```

Do not create all node pairs unless the data defines a complete graph.
Do not infer reverse arcs from a directed arc.

For an undirected edge, determine whether it means:

- two directed arcs with separate capacities;
- two directions sharing one edge capacity;
- one direction may be chosen;
- simultaneous counterflow is physically meaningful.

The correct encoding depends on the task.

## Pure minimum-cost flow

For arc flow `x[a]`, cost `c[a]`, capacity `u[a]`, and node balance `b[n]`:

```text
minimize    sum_a c[a] x[a]
subject to  sum_{a out of n} x[a] - sum_{a into n} x[a] = b[n]
            0 <= x[a] <= u[a]
```

If all balances and capacities are integral, the pure directed network-flow LP
has an integral extreme-point solution. Do not add integer variables merely
because units are countable unless side constraints destroy this property or
the checker requires indivisible decisions.

Check:

```text
sum_n b[n] = 0
```

after accounting for permitted shortage, disposal, creation, or loss.

## Maximum flow

For a general directed graph, introduce explicit flow value `v`:

```text
source:  outflow(s) - inflow(s) = v
sink:    inflow(t) - outflow(t) = v
middle:  inflow(n) = outflow(n)
maximize v
```

Do not maximize total source outflow if arcs can enter the source. Do not
maximize total sink inflow if arcs can leave the sink.

When standard semantics forbid inflow to the source or outflow from the sink,
remove or fix those arcs explicitly.

## Shortest path

Use a unit-flow model:

```text
outflow(s) - inflow(s) = 1
outflow(t) - inflow(t) = -1
outflow(n) - inflow(n) = 0
minimize sum_a cost[a] x[a]
```

For nonnegative costs, Dijkstra may be preferable. For negative costs without
negative cycles, use Bellman-Ford or a solver model. Binary arc variables are
not required for a basic single-commodity shortest-path LP, but may be required
by side constraints.

Do not accept a path artifact merely because flow balance holds. Decompose the
selected flow and reject extra cycles unless they are permitted and correctly
costed.

## Transportation and transshipment

Transportation is a bipartite special case:

```text
sum_j x[i,j] <= supply[i]
sum_i x[i,j] >= or = demand[j]
```

Choose equality or inequality from the business semantics:

- equality when all demand must be exactly satisfied;
- `>=` only when oversupply is meaningful;
- shortage variables when unmet demand is allowed;
- disposal variables when unused supply requires explicit treatment.

Transshipment adds intermediate balance nodes and potentially arc capacities.

## Lower bounds and circulation

For:

```text
l[a] <= x[a] <= u[a]
```

substitute:

```text
x[a] = l[a] + y[a]
0 <= y[a] <= u[a] - l[a]
```

Adjust node balances:

```text
b'[n] = b[n]
        - sum_{a out of n} l[a]
        + sum_{a into n} l[a]
```

Validate the sign with a one-arc example before coding a large model.

A feasible circulation has zero external balance at every node after
transformation. For feasibility algorithms, use a super-source/super-sink
construction as described in the advanced reference.

## Multi-source and multi-sink flow

Either retain node balances directly or add:

- a super-source connected to real sources;
- a super-sink connected from real sinks.

Set connecting capacities to actual supply/demand bounds, not an arbitrary
large constant. Preserve costs if using the transformation in a min-cost model.

## Multi-commodity flow

For commodity `k`:

```text
sum_out f[k,a] - sum_in f[k,a] = b[k,n]
```

Shared capacity:

```text
sum_k resource_use[k,a] f[k,a] <= capacity[a]
```

Do not give each commodity the full capacity independently.

Clarify:

- fractional/splittable flow;
- unsplittable one-path demand;
- commodity-specific allowed arcs;
- commodity-specific cost or resource consumption;
- whether opposite directions share physical capacity.

Multi-commodity flow loses the pure network matrix structure and can be large
even when flows are continuous.

## Fixed-charge network design

Use activation binary `y[a]`:

```text
sum_k f[k,a] <= capacity[a] y[a]
fixed_cost[a] y[a] + variable_cost[k,a] f[k,a]
```

Use the actual capacity as the linking bound. If capacity is expandable, model
base, expansion, and activation decisions without double-counting.

If a node/facility must open before incident arcs can be used, add the
appropriate node-arc links.

## Time-expanded networks

Create state nodes such as `(location, time)` and arcs for:

- movement;
- waiting/holding;
- service or processing;
- transfer;
- charging, replenishment, or recovery.

Check:

- time direction is acyclic unless backward transitions are intentional;
- travel and processing durations map to correct destination layers;
- inventory/occupancy capacities live on the correct holdover arcs;
- initial and terminal states are represented;
- time discretization does not silently change feasibility.

Time-expanded models can grow rapidly. Generate only reachable states and
feasible transitions.

## Flow with losses or gains

Standard conservation is invalid when an arc transforms quantity:

```text
inflow contribution at j = gain[i,j] * x[i,j]
```

Examples include water loss, energy efficiency, yield, currency exchange, and
material conversion.

Generalized-flow models can permit amplification cycles. Inspect bounds and
objective carefully to avoid artificial unbounded production.

## Preprocessing

- Remove arcs forbidden for all commodities.
- Build commodity-specific reachability from source to sink.
- Reject commodities with no feasible path.
- Remove arcs that cannot lie on any source-sink path.
- Aggregate parallel arcs only when capacities, costs, and activation semantics
  remain equivalent.
- Tighten each arc capacity by total reachable demand.
- Detect disconnected supply/demand components.
- Check balance totals by component.
- Remove dominated parallel arcs when one has no fixed-charge tradeoff.
- Scale units to avoid coefficients differing by many orders of magnitude.

Keep a count of removed nodes/arcs and validate fixed commitments before
filtering.

## Formulation strengthening

- Link every flow to activation with the tightest capacity.
- Add cut-set capacity inequalities for mandatory demand when useful.
- Add node activation links.
- Break symmetry among identical candidate arcs or facilities.
- For unsplittable flow, strengthen path/arc binaries with source and sink
  degree rows.
- For survivability, use cut or scenario separation rather than enumerating all
  failures when appropriate.
- For time-expanded networks, prune unreachable states and add terminal
  reachability bounds.

## Solve strategy

### Pure polynomial network problem

Use an exact graph/network algorithm when:

- the formulation exactly matches the algorithm;
- all required features are supported;
- the installed implementation is available;
- the result can be exported and independently validated.

Otherwise use PySCIPOpt.

### Compact LP/MIP

1. Build sparse variables and named balances.
2. Solve a feasibility or LP relaxation when diagnosing.
3. Add fixed-charge or unsplittable binaries only when required.
4. set time/gap limits;
5. retain and validate any incumbent;
6. export arc/path decisions;
7. run the evaluator.

### Decomposition

Consider:

- path-based column generation for many candidate paths;
- Lagrangian relaxation of shared capacities;
- Benders decomposition for design plus operational flow;
- scenario decomposition for disruptions;
- rolling-horizon decomposition for time-expanded networks.

Use `column-generation` for exact pricing/master details and
`stochastic-optimization` for scenario and nonanticipativity structure.

## PySCIPOpt execution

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

Record optimal, gap-limited, and time-limited incumbent states distinctly.

## Export and independent validation

Export only real arcs with nonzero flow above an appropriate tolerance. Preserve:

- commodity;
- origin and destination;
- period/scenario if present;
- quantity;
- activation or investment decisions;
- path identifier when required.

From the exported artifact:

1. reject unknown or forbidden arcs;
2. aggregate duplicate rows deliberately;
3. recompute node balance residuals;
4. recompute shared and commodity-specific capacities;
5. verify lower bounds and activation;
6. verify time/state transitions;
7. decompose paths when unsplittable/path output is required;
8. detect unexplained cycles;
9. recompute every objective term;
10. run the public evaluator.

Use tolerances that match coefficient scale and checker precision. Do not hide
material infeasibility with a large tolerance.

## Common failure modes

- Variables are created for nonexistent arcs.
- Reverse arcs are inferred without authorization.
- Node balance sign changes between code and validator.
- Source total outflow is mistaken for max-flow value.
- Each commodity receives full shared capacity.
- Undirected capacity is double-counted in both directions.
- Lower-bound balance adjustment uses the wrong sign.
- A fixed-charge arc carries flow without activation.
- Integer variables are added to a pure integral flow LP without need.
- Unsplittable demand is modeled as fractional flow.
- Time-expanded holdover arcs create or destroy inventory incorrectly.
- Negative-cost or gain cycles cause unrealistic circulation.
- Flow export omits zero-cost cycles selected by the model.
- Solver objective is trusted without recomputing the exported artifact.
- A time-limit incumbent is called optimal.

## Completion checklist

- `model.md` states graph direction and balance sign convention.
- Variables exist only on real feasible arcs/states.
- Supply and demand totals are consistent or intentionally relaxed.
- Shared capacities aggregate all relevant commodities and directions.
- Lower bounds, fixed charges, periods, scenarios, and transformations are
  complete.
- Pure flow integrality is exploited when valid.
- SCIP time/gap limits are set for MIP solves.
- Exported flow/path rows pass independent balance and capacity checks.
- Objective is recomputed from exported decisions.
- Public evaluator passes.
- `solve_log.md` records preprocessing, status, objective, bound, gap, and
  validation residuals.

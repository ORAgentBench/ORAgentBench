---
name: column-generation
description: Formulate, implement, stabilize, and debug Dantzig-Wolfe decomposition, restricted master problems, pricing subproblems, column generation, branch-and-price, and integer restricted-master heuristics for cutting stock, set covering, set partitioning, routing, crew scheduling, packing, production planning, and other models with too many variables to enumerate. Use when columns represent complete patterns, routes, schedules, duties, or plans and missing variables can be priced from master dual values.
---

# Column Generation

## Purpose

Solve LP relaxations with implicitly many variables by alternating between a restricted master problem and one or more pricing problems. Preserve the distinction between:

- LP column generation;
- integer restricted-master completion;
- heuristic pricing;
- exact pricing;
- exact branch-and-price.

Run [scripts/cutting_stock_cg.py](scripts/cutting_stock_cg.py) for a tested PySCIPOpt cutting-stock example with real dual values and no plotting dependencies.

## Runtime boundary

- Use PySCIPOpt for the restricted master, pricing MIP, and integer completion.
- Do not use PuLP/CBC, OR-Tools, or estimated dual values.
- Disable presolve only for the LP restricted master when stable access to named master-row duals is required.
- Keep presolve enabled for pricing and final integer models.
- Do not add convergence or pattern plots. Log an iteration table.
- Do not describe root-node column generation as branch-and-price.

## Initial assessment

### Structural test

Column generation is appropriate when:

1. a column has a complete operational meaning;
2. enumerating all columns is impossible or wasteful;
3. only a moderate number of linking constraints connect columns;
4. a pricing problem can optimize reduced cost;
5. initial feasible columns can be built;
6. the LP relaxation is useful.

Typical columns:

- a cutting pattern;
- a vehicle route;
- a crew duty;
- a machine schedule;
- a bin packing pattern;
- a production plan for one facility;
- a feasible shift pattern;
- a path through a time-expanded network.

### Reject column generation when

- the compact formulation already solves reliably;
- the decomposition produces nearly as many linking rows as original variables;
- pricing is harder than the entire compact model and has no exploitable structure;
- column integrality is essential but no branching strategy can be integrated;
- dual values are unavailable or unreliable;
- the requested result needs only a fast feasible heuristic and a simpler approach suffices.

## Dantzig-Wolfe view

Suppose local decisions `x_k` for block `k` must belong to a polytope or discrete feasible set `X_k`, while linking constraints couple blocks:

```text
minimize    sum_k c_k' x_k
subject to  sum_k A_k x_k >= b
            x_k in X_k
```

Represent each feasible extreme point or pattern `p` of block `k` by column `a_kp = A_k x_kp` with cost `c_kp = c_k' x_kp`, and weight `lambda_kp`.

The master contains linking constraints and usually convexity constraints:

```text
minimize    sum_k sum_p c_kp lambda_kp
subject to  sum_k sum_p a_ikp lambda_kp >= b_i       for each linking row i
            sum_p lambda_kp = 1                       for each convexity block k
            lambda_kp >= 0
```

The pricing problem for block `k` uses dual values from both linking and convexity rows. Include every applicable dual term.

## Set-covering and set-partitioning master

For columns `j`, item-column incidence `a_ij`, and cost `c_j`:

```text
minimize    sum_j c_j lambda_j
subject to  sum_j a_ij lambda_j >= 1     set covering
```

or:

```text
sum_j a_ij lambda_j = 1                  set partitioning
```

With master dual values `pi_i`, reduced cost is:

```text
rc_j = c_j - sum_i pi_i a_ij
```

For minimization, a column is improving when `rc_j < 0`, subject to the solver's row-sign convention. Validate signs with a known candidate column before trusting the loop.

## Core algorithm

1. Construct initial feasible columns.
2. Build the restricted master with continuous column variables.
3. Solve the LP to optimality.
4. extract dual values from named master constraints;
5. solve each pricing problem;
6. canonicalize and validate candidate columns;
7. add one or several columns with reduced cost below `-tolerance`;
8. repeat until exact pricing proves no improving column exists;
9. solve an integer restricted master over generated columns;
10. independently validate selected columns and objective.

Pseudocode:

```text
columns <- initial_columns
repeat:
    rmp_solution, duals <- solve_continuous_master(columns)
    candidates <- solve_pricing(duals)
    improving <- valid unique candidates with rc < -tol
    if improving is empty:
        stop
    columns <- columns union improving
```

## Initial columns

The restricted master must be feasible.

Strategies:

- one trivial column per demand row;
- singleton routes or duties;
- one-item cutting patterns;
- greedy feasible schedules;
- historical operational plans;
- columns from a compact heuristic;
- artificial columns with a prohibitively high cost.

Artificial columns are diagnostic and must disappear from a valid final solution. If any remain positive, either the original model is infeasible or pricing/decomposition is incomplete.

## PySCIPOpt master duals

Use a continuous LP and keep row handles available:

```python
from pyscipopt import Model, SCIP_PARAMSETTING, quicksum


def solve_rmp(columns, costs, rhs):
    model = Model("rmp")
    model.hideOutput()
    model.setPresolve(SCIP_PARAMSETTING.OFF)

    use = [
        model.addVar(lb=0.0, vtype="C", name=f"lambda[{j}]")
        for j in range(len(columns))
    ]
    rows = [
        model.addCons(
            quicksum(columns[j][i] * use[j] for j in range(len(columns))) >= rhs[i],
            name=f"cover[{i}]",
            modifiable=True,
        )
        for i in range(len(rhs))
    ]
    model.setObjective(
        quicksum(costs[j] * use[j] for j in range(len(columns))),
        "minimize",
    )
    model.optimize()
    if model.getStatus() != "optimal":
        raise RuntimeError(f"RMP status: {model.getStatus()}")
    duals = [model.getDualsolLinear(row) for row in rows]
    return model.getObjVal(), duals
```

Mark master rows `modifiable=True`; these are the rows to which future columns conceptually add coefficients, and SCIP must keep them available in transformed form. Do not read duals from a MIP master. Do not substitute estimated values when dual extraction fails.

## Cutting-stock pricing

For roll width `W`, item widths `w_i`, and one-roll cost `1`, solve integer knapsack:

```text
maximize    sum_i pi_i y_i
subject to  sum_i w_i y_i <= W
            y_i nonnegative integer
```

Then:

```text
reduced_cost = 1 - pricing_value
```

Scale decimal widths to integers using an explicit common unit. Avoid direct floating-point equality in pattern construction.

Initial patterns that cut only one item type are feasible when each width fits, but mixed patterns are often needed for a strong LP.

## Vehicle-routing pricing

Use one route variable per feasible route:

```text
minimize    sum_r route_cost_r lambda_r
subject to  sum_r incidence_ir lambda_r = 1     for each customer i
```

Pricing seeks a feasible route minimizing:

```text
route_cost - sum_i pi_i incidence_i
```

This is generally a resource-constrained shortest path, not an ordinary shortest path. Resources can include:

- vehicle capacity;
- time windows;
- duty duration;
- pickup-delivery precedence;
- breaks;
- battery or fuel;
- maximum stops;
- elementarity.

### Labeling requirements

A label should track node, cost, resources, and visited-state information needed by the relaxation. Apply dominance only when one label is no worse in cost and every relevant resource and is compatible with the same future decisions.

Common relaxations:

- elementary shortest path: exact but expensive;
- ng-route relaxation: controls cycles with neighborhood memory;
- non-elementary relaxation: faster but weaker.

### Multiple depots or vehicle types

Use separate pricing blocks when costs, capacity, eligibility, or convexity constraints differ. Include block-specific convexity duals in reduced cost.

## Crew-scheduling pricing

The master selects legal duties covering trips. Pricing constructs a legal duty under:

- sign-on/sign-off rules;
- connection times;
- maximum duty duration;
- meal/rest rules;
- base compatibility;
- qualification;
- labor agreement limits.

Build a resource-constrained path on a trip connection graph. A path that has negative reduced cost but violates a labor rule is not a valid column.

## Production-plan pricing

Decompose by facility, product family, asset, or time block. Each column is a complete local plan and contributes:

- production or service quantities to linking rows;
- resource usage;
- local setup and operating cost.

Pricing minimizes local cost minus linking dual rewards. Convexity constraints ensure one plan or a convex combination per block.

## Bin packing and cutting patterns

Use one column per feasible packing pattern. Pricing is a knapsack or multidimensional knapsack. For multidimensional capacity, include every resource dimension. Add symmetry handling and canonical ordering so equivalent patterns are not duplicated.

## Pricing strategies

### Exact pricing

Required to prove LP convergence. Solve until the optimal pricing objective confirms no negative reduced cost.

### Heuristic pricing

Use before exact pricing to find improving columns quickly:

- greedy insertion;
- dynamic programming with reduced state;
- local search from prior columns;
- restricted candidate arcs;
- relaxed resource constraints followed by repair.

If heuristic pricing finds nothing, run exact pricing before declaring convergence.

### Multiple-column pricing

Add several diverse negative-reduced-cost columns per iteration when:

- the pricing solver can enumerate alternatives;
- several blocks price independently;
- tailing off is severe;
- one best column changes the duals too little.

Avoid adding many nearly duplicate columns.

## Column validation and identity

For every candidate:

- verify operational feasibility;
- recompute cost;
- recompute every master coefficient;
- recompute reduced cost from extracted duals;
- reject empty columns;
- canonicalize as an immutable tuple;
- reject duplicates;
- reject columns with reduced cost above tolerance.

For routes, canonical identity must respect direction and depot conventions. For patterns, store quantities in fixed item order.

## Degeneracy and tailing off

Symptoms:

- many iterations with tiny LP improvement;
- oscillating duals;
- repeated columns;
- reduced costs near tolerance;
- large inactive column pools.

Responses:

- improve initial columns;
- add several columns per iteration;
- smooth duals;
- use box or proximal stabilization;
- retain high-quality historical duals;
- tighten pricing dominance;
- remove long-inactive columns carefully;
- switch from heuristic to exact pricing at appropriate times.

## Dual stabilization

### Smoothing

Use stabilized duals:

```text
pi_stab = alpha * pi_current + (1-alpha) * pi_center
```

Price with stabilized values but periodically verify true reduced costs using current master duals. Poor stabilization can hide valid columns.

### Box stabilization

Restrict dual movement around a center and update the box as progress occurs. This is more principled but requires a modified master.

### Penalty or proximal stabilization

Penalize deviation from a dual center. Use only with a correct derivation; do not modify duals ad hoc and still claim exact convergence.

## Column-pool management

Track:

- age since last positive use;
- current value;
- reduced cost;
- generation source;
- operational signature.

Possible policies:

- retain all columns for small masters;
- remove duplicate and dominated columns;
- remove old inactive columns after preserving a recovery pool;
- periodically rebuild a compact master;
- retain columns selected in integer solutions.

Removing columns can cause cycling or loss of useful bases. Keep enough diversity and permit regeneration.

## Integer completion

After LP convergence, rebuild the restricted master with integer or binary column variables.

For minimization:

- converged CG LP objective is a lower bound;
- integer restricted-master objective is an upper bound if feasible;
- their difference is a restricted-column integrality gap.

The integer solution may improve if more columns are generated using:

- duals from additional branch nodes;
- columns targeted to fractional structure;
- local route/pattern recombination;
- diving or fixing strategies.

Do not call the integer restricted master globally optimal unless the full integer problem is proven.

## Branch-and-price

Branch-and-price embeds column generation at branch-and-bound nodes.

### Branching requirements

Branching must:

- partition the integer solution space;
- avoid directly branching on temporary column variables when possible;
- be expressible in pricing;
- preserve solvable subproblem structure.

### Ryan-Foster branching

For set partitioning, choose a pair of items:

- together branch: require both items to occur in the same selected column;
- separate branch: prohibit columns containing both.

Pricing must enforce the node's pair restrictions.

### Arc or edge branching

For routing, branch on whether an original arc is used. Pricing then forces or forbids the arc. This is often more stable than branching on a route variable.

### Node processing

At each node:

1. inherit compatible columns;
2. impose branching constraints;
3. solve node RMP;
4. price under branch restrictions;
5. use the converged LP bound for pruning;
6. branch if fractional and not pruned.

A high-level sketch without node-consistent pricing is not an implementation of branch-and-price.

## Parallel pricing

Parallelize when subproblems are independent by depot, vehicle type, facility, commodity, or block. Merge results deterministically, validate duplicates, and avoid unsafe concurrent mutation of the master.

## Numerical tolerances

- Use a reduced-cost tolerance larger than raw floating-point noise.
- Keep coefficients and units reasonably scaled.
- Recompute reduced cost independently.
- Avoid adding a column whose apparent improvement is only numerical error.
- Use integer scaling for physical dimensions where possible.

## Diagnostics

### RMP infeasible

- check initial column coverage;
- add artificial columns;
- inspect linking-row direction;
- verify convexity rows;
- check whether original data is infeasible.

### No improving column at iteration one

- verify dual extraction;
- verify row signs;
- verify all dual terms in pricing;
- test one manually known mixed pattern or route;
- ensure pricing objective sense is correct.

### Pricing unbounded

- add missing resource bounds;
- inspect negative cycles;
- verify convexity dual handling;
- check whether a column may repeat activities indefinitely.

### Duplicate columns

- canonicalize;
- use a set of signatures;
- remove symmetric representations;
- ensure pricing excludes the current pattern if necessary.

### Fractional final LP

Expected in set covering/partitioning. Solve the integer master or implement branch-and-price.

### Heuristic pricing stalls

Run exact pricing. A heuristic failure to find a column is not an optimality certificate.

## Reporting

Record:

| Iteration | RMP LP objective | Columns | Added | Best true reduced cost | Pricing status | Time |
|---|---:|---:|---:|---:|---|---:|

Final report:

- decomposition and column meaning;
- master constraints and pricing formulation;
- initial-column method;
- exact/heuristic pricing sequence;
- stabilization and pool policy;
- LP bound;
- integer restricted-master objective;
- gap;
- number of generated and selected columns;
- whether exact branch-and-price was performed.

## Final checklist

- Initial RMP is feasible.
- Master variables are continuous during pricing iterations.
- Dual values are real solver duals.
- Reduced-cost signs are verified.
- Pricing columns satisfy all local rules.
- Duplicate columns are rejected.
- Exact pricing is used before LP-optimality claims.
- Integer completion is distinguished from branch-and-price.
- Exported selected columns pass an independent checker.

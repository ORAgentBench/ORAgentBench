---
name: multi-objective-optimization
description: Formulate, solve, and compare optimization problems with conflicting objectives using payoff tables, normalized weighted sums, epsilon-constraint sweeps, lexicographic optimization, goal programming, achievement scalarization, Pareto dominance, nondominated sorting, and preference-based selection. Use when a task balances cost, service, emissions, resilience, fairness, risk, quality, or other competing metrics and requires defensible trade-off solutions rather than one arbitrary blended objective.
---

# Multi-Objective Optimization

## Purpose

Generate and validate efficient trade-off solutions while keeping every objective's direction, unit, and business interpretation explicit. Avoid hiding priorities inside arbitrary weights.

Run [scripts/epsilon_network_design.py](scripts/epsilon_network_design.py) for a tested PySCIPOpt facility-location example that generates a cost-versus-service Pareto table with the epsilon-constraint method and no plotting.

## Runtime boundary

- Use repeated PySCIPOpt solves for exact or bounded trade-off points.
- Use pure Python or NumPy for dominance filtering and decision analysis.
- Do not assume `pymoo`, Platypus, jMetal, DEAP, or commercial multi-objective APIs exist.
- Do not add Pareto plots, 3D charts, or parallel-coordinate visualizations.
- Report trade-offs as CSV/JSON or Markdown tables.

## Initial assessment

### Objectives

For each objective record:

- expression;
- minimize or maximize;
- unit;
- evaluation time window;
- population or assets covered;
- hard threshold, aspiration, or priority;
- whether it is optimized or only reported.

Examples:

- total cost;
- profit;
- distance or response time;
- fill rate;
- carbon emissions;
- shortage;
- resilience under disruption;
- workload imbalance;
- number of changes from an incumbent plan.

### Decision-maker information

Determine whether:

- priorities are strict;
- acceptable bounds are known;
- weights are meaningful;
- the full frontier is needed;
- one compromise solution is required;
- preferences will be provided interactively;
- some objectives are actually hard constraints.

### Problem structure

- Is the feasible set continuous and convex?
- Are there binary or integer decisions?
- Is each single-objective model solvable exactly?
- How expensive is one solve?
- Is an evolutionary approximation necessary?

## Core concepts

## Dominance

For minimization objectives, solution `a` dominates `b` when:

- `a` is no worse in every objective;
- `a` is strictly better in at least one objective.

For maximization objectives, transform sign consistently for internal comparisons or implement direction-aware comparisons.

### Weak dominance

`a` weakly dominates `b` if it is no worse in every objective without requiring strict improvement. Use strict Pareto dominance for filtering duplicates and efficient points.

## Pareto efficient solution

A feasible solution is Pareto efficient if no feasible solution dominates it. The Pareto front is the set of objective vectors of efficient solutions.

An efficient solution is not automatically the preferred operational solution; it only means no objective can improve without worsening another.

## Supported and unsupported points

Weighted sums recover supported efficient points on the convex hull of the attainable objective set. Mixed-integer problems can have unsupported nondominated points that no positive weighted sum finds.

Use epsilon constraints or achievement scalarization when unsupported points matter.

## Ideal, nadir, and payoff information

### Ideal point

The ideal value for objective `k` is its single-objective optimum:

```text
ideal_k = min_x f_k(x)
```

The vector of all ideal values is usually infeasible.

### Nadir or reference worst value

The true nadir is the componentwise worst value over the Pareto set and may be difficult to compute. Use a clearly labeled approximation from the payoff table or generated frontier.

### Payoff table

For each objective:

1. optimize that objective alone;
2. evaluate every other objective at the resulting solution;
3. store status, bound, and objective vector.

The payoff table reveals:

- scale;
- conflicts;
- duplicate endpoints;
- useful epsilon ranges;
- normalization denominators.

## Method selection

| Preference structure | Method |
|---|---|
| Strict priority order | Lexicographic optimization |
| Interpretable limits on secondary objectives | Epsilon-constraint |
| Defensible compensatory weights | Normalized weighted sum |
| Explicit target levels | Goal programming |
| Need unsupported points | Epsilon-constraint or achievement scalarization |
| Expensive black-box objectives | Multi-objective metaheuristic |
| Need broad frontier for an integer model | Adaptive repeated exact solves |

## Lexicographic optimization

Use when objective priority is absolute.

Procedure:

1. optimize primary objective `f1`;
2. add `f1 <= f1* + tolerance` for minimization;
3. optimize `f2`;
4. constrain `f2` similarly;
5. continue.

Set tolerances from business acceptability and solver numerical scale. Avoid giant coefficients intended to mimic priorities.

Example:

1. minimize unmet critical demand;
2. keep unmet demand at optimum;
3. minimize total cost;
4. keep cost within 0.1%;
5. minimize plan changes.

## Epsilon-constraint method

Choose one primary objective and constrain others:

```text
minimize    cost(x)
subject to  service(x) >= epsilon_service
            emissions(x) <= epsilon_emissions
            x in X
```

### Grid design

- derive feasible ranges from single-objective endpoints;
- use business-relevant thresholds;
- start coarse;
- refine intervals where objective changes sharply;
- stop at infeasible thresholds;
- expect duplicate points in integer models.

### Augmented epsilon constraint

Add a small reward for secondary-objective improvement to avoid weakly efficient solutions, but scale it carefully so the primary objective remains dominant.

## Weighted sum

Do not combine raw dollars, tons, minutes, and percentages directly.

For minimization:

```text
normalized_k(x) =
    (f_k(x) - ideal_k) / max(reference_worst_k - ideal_k, tolerance)
```

Then:

```text
minimize sum_k weight_k normalized_k(x)
```

Requirements:

- nonnegative weights;
- weights sum to one;
- all objectives transformed to the same direction;
- normalization range documented;
- sensitivity to weights reported.

Weights represent trade-offs only after normalization.

## Goal programming

For target `target_k`, create positive and negative deviations:

```text
f_k(x) + d_minus_k - d_plus_k = target_k
```

Penalize only undesirable directions:

- cost above target: penalize `d_plus`;
- service below target: penalize `d_minus`;
- exact target: penalize both.

Normalize deviations or use preemptive priorities. Otherwise objectives with large units dominate.

## Achievement scalarizing functions

Use a reference point `r` and scaling `w_k`:

```text
minimize max_k w_k (f_k(x) - r_k)
         + rho sum_k w_k (f_k(x) - r_k)
```

The small augmentation `rho` discourages weakly efficient solutions. Linearize the maximum with an auxiliary variable.

This method can find unsupported points and is useful for interactive preference refinement.

## Minimax and compromise programming

Minimize the largest normalized regret from the ideal:

```text
minimize max_k normalized_k(x)
```

Or minimize an `L_p` distance to an aspiration or ideal point. State that the metric and normalization define the chosen compromise.

## Evolutionary multi-objective methods

Use only when repeated exact solves are impractical or objectives are black-box/nonlinear.

### NSGA-II concepts

1. maintain a population;
2. perform nondominated sorting;
3. compute crowding distance within each front;
4. select by rank then crowding;
5. apply representation-safe crossover and mutation;
6. combine parents and offspring;
7. retain the best diverse population.

### Constraint handling

Use:

- feasibility-first ranking;
- decoder or repair;
- total constraint violation;
- problem-specific operators.

Do not depend on `pymoo`. Implement only the needed sorting, crowding, and operators with pure Python/NumPy, or use the metaheuristic skill.

### Quality measures

Possible metrics:

- hypervolume relative to a stated reference point;
- epsilon indicator;
- generational distance when a reference front exists;
- spacing or spread;
- number of feasible nondominated points.

Do not report hypervolume without the reference point and objective normalization.

## Exact frontier generation

### Basic sweep

1. build payoff table;
2. select primary objective;
3. choose epsilon values;
4. build a fresh model per point;
5. solve under consistent limits;
6. extract solution only with an incumbent;
7. recompute all objectives;
8. filter duplicates and dominated points.

### Adaptive refinement

Start with endpoint solutions. Between neighboring nondominated points:

- add a midpoint epsilon;
- solve;
- retain if new and nondominated;
- continue where trade-off slopes or objective gaps are large.

This uses solves where the frontier changes rather than on a dense uniform grid.

## PySCIPOpt repeated solves

Build a fresh model for each trade-off point:

```python
def solve_epsilon(build_model, service_floor):
    model, variables, metrics = build_model()
    model.addCons(metrics["service"] >= service_floor, name="service_floor")
    model.setObjective(metrics["cost"], "minimize")
    model.optimize()
    if model.getNSols() == 0:
        return None
    return {
        "service_floor": service_floor,
        "cost": model.getVal(metrics["cost"]),
        "service": model.getVal(metrics["service"]),
        "status": str(model.getStatus()),
        "bound": model.getDualbound(),
        "gap": model.getGap(),
    }
```

Avoid modifying objective and constraints repeatedly on a transformed model unless the solver workflow is explicitly reset correctly.

## Pareto filtering

Convert objectives to minimization orientation:

```python
def dominates(a, b, keys, tol=1e-8):
    no_worse = all(a[key] <= b[key] + tol for key in keys)
    strictly_better = any(a[key] < b[key] - tol for key in keys)
    return no_worse and strictly_better
```

Before filtering:

- independently recompute values;
- merge numerical duplicates;
- exclude infeasible points;
- preserve original units and directions for reporting.

## Network design: cost versus service

Typical variables:

- open facility;
- assign or ship customer demand;
- optional shortage;
- capacity expansion.

Cost objective:

- fixed opening;
- transport;
- handling;
- expansion;
- shortage penalty.

Service objective:

- demand-weighted distance;
- response time;
- maximum distance;
- fraction within a threshold;
- unmet demand.

Do not call total distance an average unless divided by the correct served-demand denominator.

Use epsilon constraints such as:

```text
service_distance <= limit
coverage_within_target >= target
unmet_demand <= tolerance
```

## Sustainable supply chain

### Economic

- investment;
- operating cost;
- transport;
- inventory;
- disruption loss.

### Environmental

- scope-specific emissions;
- energy;
- waste;
- water;
- recycled content.

### Social

- local employment;
- safety risk;
- supplier compliance;
- community impact;
- equitable service.

Define social metrics carefully. A convenient score with no source or denominator should not be optimized as if it were objective data.

## Resilience and risk objectives

Possible objectives:

- expected cost;
- CVaR;
- worst unmet demand;
- recovery time;
- number of disrupted customers;
- redundancy;
- plan-change magnitude.

Risk measures may require scenario variables and belong to the stochastic-optimization workflow. Use both skills when objectives are scenario-based.

## Fairness objectives

Examples:

- maximum workload minus minimum workload;
- maximum regional service shortfall;
- absolute deviation from target allocation;
- lexicographic max-min service.

Avoid ratio objectives with zero or changing denominators. Specify whether unavailable or ineligible resources are included in fairness comparisons.

## Interactive decision making

1. generate a coarse nondominated set;
2. present objective table and decision summaries;
3. ask for preferred ranges or aspiration levels;
4. restrict or reweight the preferred region;
5. generate more points;
6. repeat until a selection rule is clear.

Do not require graphical interaction. A ranked table and threshold questions are sufficient.

## Selecting one final solution

Use a stated rule:

- lexicographic priority;
- acceptable service with minimum cost;
- minimum normalized distance to ideal;
- minimax regret;
- aspiration-level achievement;
- decision-maker selection.

Do not silently choose the lowest weighted-sum score if weights were arbitrary.

## Knee points

A knee point has a large loss in one objective for a small gain in another beyond that point. Knee detection depends on normalization and frontier geometry.

Use knee information as decision support, not as an automatic universal optimum.

## Solver status and gaps

Each frontier point can have a different status:

- optimal;
- feasible under time limit;
- infeasible epsilon level;
- no incumbent;
- numerical failure.

Store the bound and gap per point. A frontier built from unproven incumbents is an approximate frontier.

## Common failure modes

### Raw weighted objectives

Large-unit objectives dominate.

### Wrong directions

Maximization objectives are compared as minimization or vice versa.

### Infeasible ideal point

Single-objective optima are presented as one attainable solution.

### Weighted-sum incompleteness

Unsupported integer Pareto points are missed.

### Weakly efficient epsilon solutions

Secondary objectives are unnecessarily poor at the same primary value.

### Duplicate points

Many weight or epsilon values map to the same integer solution.

### Objective mismatch

The solver expression and exported-solution metric use different definitions or denominators.

### Hidden preference

An arbitrary normalization range or reference point silently determines the result.

### Plot-only analysis

A chart is produced without solution rows, statuses, bounds, or validation.

## Reporting

### Payoff table

| Optimized objective | Cost | Service | Emissions | Status | Gap |
|---|---:|---:|---:|---|---:|

### Pareto table

| Point | Cost | Service | Emissions | Method parameter | Status | Gap | Decision summary |
|---|---:|---:|---:|---|---|---:|---|

Include:

- objective definitions and units;
- directions;
- payoff table;
- normalization or epsilon ranges;
- method and parameters;
- nondominance tolerance;
- feasibility verification;
- marginal trade-offs;
- final selection rule.

## Final checklist

- Every objective is defined and independently recomputed.
- Directions and units are explicit.
- Single-objective endpoints are solved.
- The ideal vector is not claimed feasible.
- Weighted objectives are normalized.
- Epsilon levels and infeasibility are reported.
- Duplicate and dominated points are removed.
- Unsupported points are considered for integer models.
- Each point has status, bound, and gap.
- The final selected point follows an explicit preference rule.

# Search, Solution Quality, and Numerics

## Contents

1. Read the search phase
2. Diagnose no incumbent
3. Separate incumbent and bound quality
4. Diagnose formulation burden
5. Diagnose numerical risk
6. Choose a targeted repair
7. Compare repairs fairly

## 1. Read the search phase

Use telemetry to locate effort:

```text
construction -> presolve -> root relaxation -> feasibility search
             -> incumbent improvement -> bound proof
```

Relevant evidence:

- original and transformed model size;
- presolve time and reductions;
- first root LP time and iterations;
- first-solution time and nodes;
- total nodes and LP iterations;
- primal/dual bounds and gap over time;
- heuristic solutions;
- numerical warnings;
- memory or limit status.

One final gap value cannot identify the phase.

## 2. Diagnose no incumbent

### Zero or few nodes

Possible mechanisms:

- model construction or presolve consumed the budget;
- root LP is large/dense or numerically difficult;
- propagation found an immediate contradiction;
- solver stopped before meaningful search.

Test a reduced coherent instance, inspect phase timings, and compare sparse or
tighter construction.

### Many nodes, no solution

Possible mechanisms:

- feasible region is very small;
- symmetry creates equivalent partial assignments;
- relaxation provides little guidance;
- feasibility depends on global structures such as routes or schedules;
- model may actually be infeasible but unproven.

Test:

- a domain constructive heuristic;
- feasibility-only objective;
- validated warm start;
- selected integrality relaxation;
- symmetry break with a known validity argument;
- alternative formulation or CP/flow subproblem.

### Warm start does not help

Confirm:

- the start is feasible under the implemented model;
- all required discrete and continuous values are set consistently;
- identifiers map to the correct variables;
- SCIP accepts the candidate;
- the start is not worse than trivial solver heuristics.

Do not infer poor solver support before validating the candidate.

## 3. Separate incumbent and bound quality

For minimization:

- **weak incumbent, useful lower bound**: improve primal construction, repair,
  local search, or neighborhoods;
- **good incumbent, weak lower bound**: strengthen formulation, bounds, cuts,
  decomposition, or symmetry handling if proof matters;
- **both weak**: reconsider formulation and decomposition;
- **small gap, slow proof**: decide whether the proof has operational value.

“Good incumbent” requires an external baseline or decision-quality assessment,
not only the solver's relative gap.

Recompute objective components. A surprisingly good objective may indicate an
omitted cost or invalid output rather than a breakthrough.

## 4. Diagnose formulation burden

Evidence pointing toward weak or oversized formulation:

- dense Cartesian products despite sparse feasibility;
- large pairwise sequencing families;
- weak big-M relaxation;
- many interchangeable resources/items;
- duplicated state variables or redundant rows;
- large scenario-time products;
- poor root bound relative to validated incumbents;
- rapid node growth with little bound progress.

Targeted repairs:

- sparse variable creation;
- tighter bounds and M values;
- stronger linking or flow formulation;
- valid symmetry breaking;
- aggregation of truly interchangeable entities;
- decomposition, column generation, or constraint programming;
- route/pattern variables when arc formulation is unsuitable;
- remove variables proven dominated or impossible.

## 5. Diagnose numerical risk

Warning signs:

- coefficient or bound magnitudes spanning many orders;
- very large M values;
- tiny penalties mixed with huge costs;
- nearly equal floating-point boundaries;
- inconsistent units;
- solution/checker disagreements near tolerances;
- status or objective sensitivity to scaling/presolve.

Large ranges are risk indicators, not proof.

Experiments:

- normalize units;
- derive tighter bounds;
- compare scaled and original formulations under matched settings;
- inspect maximum independent constraint violation;
- avoid rounding before validation;
- use explicit tolerances consistent with business units.

Do not use tighter feasibility tolerances as the first response to a semantic
model error.

## 6. Choose a targeted repair

| Evidence | First repair class |
|---|---|
| No incumbent, valid easy heuristic exists | Build and inject validated start |
| Root dominates with dense model | Sparse/reformulate |
| Many nodes, equivalent choices | Valid symmetry reduction |
| Good incumbent, poor bound | Strengthen formulation or accept practical stop |
| Weak incumbent, useful bound | Primal heuristic/local search |
| Large coefficient range and unstable checks | Rescale and tighten |
| Time spent proving a tiny gap | Revisit stopping criterion |

Avoid broad solver parameter sweeps until model and phase evidence justify them.

## 7. Compare repairs fairly

Hold constant:

- input data;
- seed where applicable;
- hardware and threads;
- time/node budget;
- solver version;
- stopping rules;
- start solution;
- validation convention.

Compare multiple instances when possible:

```text
variant | valid runs | first solution | best objective | bound/gap
        | runtime | nodes | violations | artifact accepted
```

Keep a repair only when its benefit is repeatable or its semantic correction is
required regardless of runtime.

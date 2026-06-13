# Solution Strategy and Exploratory Solves

## Contents

1. Select the method
2. Estimate scale
3. Preprocess
4. Build a feasible start
5. Design an exploratory solve
6. Interpret telemetry
7. Decide whether to improve

## 1. Select the method

Match the method to the structure:

- graph algorithm or dynamic programming for exploitable special structure;
- LP/MIP for linear economics and discrete decisions;
- constraint programming for dense logical/scheduling feasibility;
- nonlinear or conic optimization for genuine nonlinear structure;
- decomposition for separable large models;
- heuristic/metaheuristic for hard combinatorial search or rapid feasible plans;
- simulation-optimization when performance is evaluated by simulation.

Use the project's available, supportable solver stack. Solver choice also
depends on licensing, deployment, APIs, warm starts, callbacks, and operational
maintainability.

## 2. Estimate scale

Estimate the largest families before construction:

```text
variable/constraint family | index product | sparse reduction | domain
```

Pay attention to:

- binary/integer count;
- matrix density;
- pairwise sequencing variables;
- time expansion;
- scenarios;
- routes/patterns;
- symmetry.

This estimate guides formulation choice and whether decomposition is necessary.

## 3. Preprocess

Use defensible reductions:

- remove impossible eligibility or unreachable states;
- tighten bounds;
- aggregate genuinely interchangeable entities;
- fix known decisions;
- remove dominated options;
- propagate time windows;
- normalize units and numerical scale.

Keep enough information to map the solution back to original entities.

## 4. Build a feasible start

When feasibility is difficult, consider:

- greedy assignment with repair;
- earliest-deadline schedule;
- insertion heuristic;
- relaxed solution followed by rounding/repair;
- historical or baseline plan;
- sequential planning by period;
- singleton routes/patterns;
- restricted exact model.

Validate the start before using it. A warm start is useful only when it matches
the implemented model.

## 5. Design an exploratory solve

Run an exploratory solve when uncertainty about formulation or performance is
material. Choose one or more:

- parse/build test;
- coherent reduced instance;
- feasibility-only model;
- relaxation;
- short full solve;
- heuristic baseline.

The budget should be enough to reveal behavior but small enough to leave room
for improvement and final delivery. Under a tight benchmark, 5-15% of the total
budget may be reasonable. In interactive business work, a longer first solve
may be efficient if solver startup and data preparation dominate.

Capture:

- model size;
- status and incumbent availability;
- objective and best bound where meaningful;
- gap;
- first solution time;
- presolve reduction;
- node/iteration growth;
- numerical warnings;
- validation of any returned decisions.

## 6. Interpret telemetry

### Root or initialization dominates

The model may be too large/dense, poorly scaled, or expensive to presolve.

### Root solves but no feasible solution

Feasibility may be hard. Improve the start, reduce symmetry, or use a more
natural feasibility formulation.

### Good solution, weak bound

Improve formulation strength, bounds, cuts, or decomposition if proof matters.

### Strong bound, weak solution

Improve constructive heuristics, repair, warm starts, or neighborhoods.

### Small gap but slow proof

Decide whether proof is worth the compute. Operational decisions often need a
good validated solution more than a final optimality certificate.

### Fast and adequate

Stop redesigning. Validate, stress-test as needed, and deliver.

## 7. Decide whether to improve

Compare approaches only when the expected value justifies the effort. Use
similar instances/budgets and preserve the best validated solution.

Useful comparison:

```text
method | model size | solution | bound/gap | runtime | robustness
```

Do not optimize solver metrics at the expense of the real decision, output
quality, or maintainability.

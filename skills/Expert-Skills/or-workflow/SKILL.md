---
name: or-workflow
description: Execute operations-research tasks end to end, from decision and data understanding through formulation, implementation, exploratory solves, diagnosis, improvement, and delivery. Use when a task requires a complete optimization workflow rather than an isolated model, solver snippet, or debugging answer. Adapt the rigor to the decision risk, data size, solver environment, time budget, and expected deliverable.
---

# OR Workflow

## Purpose

Turn an operational question into a usable decision result. Treat optimization
as an iterative engineering process rather than a linear document-writing
exercise:

```text
understand -> inspect -> formulate -> implement -> probe -> diagnose
           -> improve -> validate -> communicate
```

Use the lightest process that still supports a reliable decision. A small
one-off analysis may need a short model note and one solve. A production,
regulated, high-value, or externally evaluated model needs stronger
traceability, tests, reproducibility, and operational validation.

## Non-negotiable boundaries

Keep only these boundaries universal:

1. Understand the decision, objective, hard requirements, and expected output
   before choosing a model.
2. Check data meaning, units, keys, and indexing before trusting equations or
   code.
3. Distinguish solver status, feasible solution quality, and proof of
   optimality.
4. Validate the delivered decisions independently enough to catch modeling,
   extraction, and serialization errors.
5. State assumptions and limitations that could materially change the result.

Everything else in this skill is guidance to apply proportionally.

## Scale the workflow

### Lightweight

Use for small, low-risk, well-specified problems:

- inspect the relevant data;
- write a compact formulation;
- implement and solve;
- check feasibility and objective;
- explain the result.

### Standard

Use for most business and time-constrained optimization tasks:

- compare plausible formulations;
- maintain a structured model specification;
- run an initial short solve;
- diagnose using solver telemetry;
- validate the exported result;
- retain a concise decision log.

### High assurance

Use when errors are expensive or the model will be reused:

- trace requirements to model components;
- validate joins, units, and scenario assumptions;
- test model-code consistency;
- maintain independent validation and negative tests;
- compare alternatives and stress cases;
- document reproducibility and operational handoff.

Do not apply high-assurance ceremony to every small problem.

## 1. Frame the decision

Identify:

- decision maker and decisions under control;
- planning horizon and decision frequency;
- objective, priorities, and trade-offs;
- hard physical/policy limits versus preferences;
- uncertainty and information timing;
- required output and how it will be used;
- solver, runtime, data, or deployment constraints;
- meaning of success: feasible plan, good plan, optimal plan, policy insight, or
  sensitivity analysis.

Restate the problem in operational language. Resolve ambiguities that alter
feasibility, objective, or delivery semantics. Record only consequential
assumptions.

For complex tasks, maintain a compact requirements map:

```text
requirement | interpretation | model treatment | validation
```

Read
[references/problem-and-data-understanding.md](references/problem-and-data-understanding.md)
for data semantics, ambiguity, large tables, joins, and early feasibility
checks.

## 2. Understand the data

Start with structure, not full ingestion. For each relevant source determine:

- columns/fields and representative rows;
- entity keys and relationships;
- units, time basis, and state conventions;
- missing values, sentinels, duplicates, and invalid ranges;
- whether the source defines entities, demand, capacity, eligibility, cost,
  state, scenarios, or output requirements.

For large CSV, TSV, JSON, or JSONL collections, run:

```bash
python scripts/inspect_data.py <file-or-directory> --rows 5
```

Resolve the script path relative to this skill directory. The script previews
schemas and sample rows and can stream row counts for delimited files. Follow
with targeted, chunked analysis rather than loading or printing an entire large
table.

Before modeling, perform the checks that matter for this problem:

- key uniqueness and referential integrity;
- unit and period consistency;
- sparse eligibility coverage;
- supply/demand and capacity summaries;
- time or network reachability;
- contradictory fixed commitments;
- suspicious sentinel values.

Do not clean or impute data silently. Preserve the distinction between observed
data, derived data, assumptions, and corrections.

## 3. Choose a modeling strategy

Identify the natural structure before selecting a library:

- assignment, transportation, or network flow;
- production, inventory, or capacity planning;
- routing;
- scheduling or rostering;
- packing or cutting;
- location or coverage;
- stochastic, robust, or multi-objective optimization;
- simulation-optimization or policy search.

Compare alternatives when the choice is consequential. Useful criteria:

- fidelity to the real decision;
- expected variable/constraint scale;
- relaxation strength and symmetry;
- side-constraint complexity;
- data and implementation effort;
- ease of constructing a feasible solution;
- ease of explaining and deploying decisions;
- solver availability and time budget.

A stronger model is not always the more complex model. Prefer the simplest
formulation that captures the important physics and performs adequately at the
required scale.

Use a specialized skill when relevant:

- `routing-optimization`
- `network-flow-optimization`
- `constraint-programming`
- `stochastic-optimization`
- `multi-objective-optimization`
- `column-generation`
- `metaheuristic-optimization`

## 4. Specify the model

Use the following six-part model brief as the default structure:

1. **Model type and scope**
2. **Sets and indices**
3. **Parameters and data**
4. **Decision variables**
5. **Constraints**
6. **Objective function**

This is a content checklist, not a mandatory filename or heading scheme. The
fifth item is constraints; a model cannot be complete with parameters repeated
in that position.

For each symbol capture enough information to implement it correctly:

- meaning;
- indices;
- domain or unit;
- source or derivation;
- relevant bounds.

For each constraint family state:

- equation or logic;
- index domain;
- operational interpretation;
- important boundary cases;
- whether it is hard or penalized.

Derive big-M values from valid bounds. If a clean bound is unavailable,
reconsider the formulation before introducing an arbitrary large constant.

Read
[references/model-specification-and-index-audit.md](references/model-specification-and-index-audit.md)
for the template and consistency checks.

## 5. Check index, unit, and semantic consistency

Before or during implementation, verify:

- every free and summation index has the intended domain;
- sparse combinations and eligibility sets are consistent;
- parameter and variable key orders match the code;
- joins use compatible identifiers;
- time/state boundaries use the correct predecessor and convention;
- both sides of each equation have compatible units;
- all important decisions are bounded and linked;
- the objective counts each economic term once;
- the required output can be derived from the decisions.

For complex models, use a mapping such as:

```text
model symbol | mathematical index | code key | data source | output field
```

Do not demand a formal table for a ten-variable model. Do demand one when index
products, sparse keys, or multiple data sources make mistakes likely.

## 6. Plan the solution approach

Choose a solver and algorithm that fit the structure and environment. Possible
stacks include direct graph algorithms, dynamic programming, LP/MIP solvers,
constraint programming, nonlinear solvers, decomposition, heuristics, or
hybrids.

Plan only the techniques justified by expected difficulty:

- preprocessing and bound tightening;
- strong formulation or specialized algorithm;
- feasible-start construction;
- warm start;
- symmetry reduction;
- decomposition;
- local search or large neighborhoods;
- time and optimality-gap limits;
- fallback behavior when proof or feasibility is difficult.

Estimate model scale before building dense index products. Count the largest
variable and constraint families and identify likely bottlenecks.

Read
[references/solve-strategy-and-probes.md](references/solve-strategy-and-probes.md)
for probe design and telemetry interpretation.

## 7. Implement cleanly

Keep these concerns separable, even if they live in one file:

```text
load and validate data
preprocess and derive parameters
build model
configure and run solver
extract decisions
validate decisions
write output/report
```

Implementation principles:

- use structured parsers for structured data;
- create sparse variables for feasible combinations;
- keep mathematical and code index order aligned;
- name important constraint families;
- avoid reading solution values before confirming an incumbent;
- keep extraction and validation separate from model construction;
- preserve precision until the output boundary;
- make runs reproducible where the solver and method permit it.

Do not force PySCIPOpt, Pyomo, Gurobi, OR-Tools, or another stack when the
project already has a suitable standard. Follow the target environment.

## 8. Run an exploratory solve

Use a short initial run when the model is new, large, uncertain, or expensive.
Its purpose is diagnosis, not final quality.

Depending on the problem, the probe may be:

- data parsing and model construction only;
- a tiny or coherent reduced instance;
- a feasibility model;
- an LP relaxation;
- a short full-model run;
- a constructive heuristic;
- a baseline policy.

Inspect what the method actually provides:

- build size and presolve reduction;
- solver status and whether a solution exists;
- objective and bound, when meaningful;
- optimality gap;
- first-solution time;
- node/iteration growth;
- numerical warnings;
- basic feasibility and output validation.

Use a small, context-dependent budget. The earlier 5-15% suggestion is a useful
benchmark under a tight total limit, not a universal rule.

## 9. Diagnose before changing the model

Classify the outcome.

### Code or data error

Fix parsing, schema, key, type, path, solver API, extraction, or serialization
issues before changing the mathematical model.

### Infeasible

First compare specification and implementation. If they agree, investigate:

- data contradictions;
- insufficient local or aggregate capacity;
- demand above available supply;
- empty eligibility;
- time-window or sequencing conflicts;
- inconsistent initial/terminal state;
- fixed commitments;
- too-small big-M;
- omitted indices, arcs, periods, or transitions;
- hard treatment of a rule that is genuinely soft.

Use IIS/conflict tools when available. Do not relax a real hard requirement
merely to obtain a solution.

### Unbounded

Look for missing bounds or conservation, beneficial cycles, sign errors,
unlimited revenue, free creation/disposal, or unlinked activation decisions.

### No solution found within the budget

Distinguish “not found” from “infeasible.” Consider a feasible-start heuristic,
smaller coherent model, tighter formulation, decomposition, or different
algorithm.

### Feasible solution

Validate first. Then use runtime, solution quality, and bound information:

- acceptable result: stop adding complexity;
- weak incumbent: improve construction or primal search;
- good incumbent but weak bound: strengthen the formulation;
- slow root or huge model: reduce/replace the formulation;
- small gap but slow proof: decide whether proof has business value;
- output rejection: inspect extraction and interpretation before optimization.

Read
[references/diagnosis-and-iteration.md](references/diagnosis-and-iteration.md)
for a fuller decision tree.

## 10. Iterate with a hypothesis

Make each significant change answer a concrete diagnosis:

```text
evidence -> hypothesis -> change -> comparable test -> keep or reject
```

Preserve the best validated solution before experiments. Compare major
alternatives under similar budgets when possible. Avoid stacking many
unmeasured changes.

Stop when:

- the result meets the practical acceptance criterion;
- remaining uncertainty is outside the model's decision value;
- further optimization costs more than its likely benefit;
- time is better spent validating or communicating the decision.

## 11. Validate and deliver

Validate at the level actually consumed by the user or downstream system:

- direct decision variables for an analytical study;
- exported rows/files for an integration;
- routes, schedules, or state trajectories for operational plans;
- policy performance across scenarios for uncertain problems.

Recompute key constraints and objective components independently when the cost
of an error justifies it. Reload serialized output for file-based workflows.
Use an external checker when one exists, but do not assume one always exists.

Communicate:

- decision recommendation or solution artifact;
- feasibility and solver status;
- objective and bound/gap where meaningful;
- assumptions and material limitations;
- important sensitivities or operational caveats;
- reproducible run instructions when needed.

Read
[references/validation-and-reporting.md](references/validation-and-reporting.md)
for proportional validation and reporting.

## Completion test

Before claiming completion, answer:

- Does the solution answer the original decision question?
- Is it feasible under the interpreted rules?
- Are solver status and solution quality described accurately?
- Can the result be consumed in the required form?
- Are material assumptions and limitations visible?

If yes, stop. Additional process artifacts are optional unless the task,
organization, or risk level requires them.

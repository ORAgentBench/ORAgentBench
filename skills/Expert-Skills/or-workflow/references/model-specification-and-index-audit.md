# Model Specification and Consistency

## Contents

1. Six-part model brief
2. Appropriate detail
3. Index consistency
4. Sparse domains
5. Time and state
6. Units and objective accounting
7. Model-code-output mapping

## 1. Six-part model brief

Use these six content areas unless the project has an established equivalent:

### Model type and scope

State the formulation family, optimization sense, time/uncertainty treatment,
and important assumptions. Explain why the chosen abstraction fits the
decision and scale.

### Sets and indices

Define entity, time, scenario, arc, route, resource, or eligibility sets.
Indicate ordering and sparse relationships where they matter.

### Parameters and data

Define coefficients, bounds, initial state, and derived values with their
indices, units, and source.

### Decision variables

Define business meaning, indices, domain, and state convention.

### Constraints

Group equations by operational meaning: balance, capacity, assignment,
eligibility, activation, sequence, time, service, risk, and boundary state.

### Objective function

Show the primary objective and material components. Explain priorities,
penalties, or multiple-objective treatment.

## 2. Appropriate detail

For a small transparent LP, a compact notation and a few equations may be
enough. For a multi-source, multi-period MIP, use a symbol table and constraint
families.

Document a detail when it helps prevent one of these errors:

- wrong index domain;
- wrong unit or timing;
- missing boundary condition;
- double-counted cost;
- incorrect hard/soft treatment;
- mismatch between model, code, and output.

Avoid documenting obvious implementation syntax as mathematical knowledge.

## 3. Index consistency

For each nontrivial expression verify:

- free indices are quantified;
- summation indices have the intended domain;
- parameter and variable index order is consistent;
- sparse keys exist;
- no required combination is removed;
- no invalid combination is created;
- first/last period and predecessor logic are defined.

Example:

```text
sum_{p: (i,p) in A} rate[i,p] x[i,p,t] <= capacity[i,t]
```

If `x` is defined only for eligible pairs `A`, summing over every product is
both inefficient and error-prone.

For complex code, compare expected and actual counts by variable/constraint
family. Large differences often reveal indexing mistakes.

## 4. Sparse domains

Represent eligibility explicitly:

```text
A_prod = {(plant, product): production is allowed}
A_ship = {(origin, destination, mode): movement is allowed}
```

Create variables only for valid combinations when practical. Precompute
adjacency maps such as eligible resources by job or outgoing arcs by node.

Also check coverage: every mandatory demand/job/request needs at least one
eligible decision path.

## 5. Time and state

Write the state convention in plain language:

```text
I[p,t] is ending inventory after period-t arrivals, production, and demand.
```

Then check:

- initial state;
- transition order;
- lead time;
- first and last period;
- terminal requirement;
- rolling-horizon commitments.

Off-by-one errors often produce feasible but operationally wrong plans.

## 6. Units and objective accounting

Check that both sides of each equation have compatible units.

Example:

```text
hours_per_unit[i,p] * production[i,p,t] <= available_hours[i,t]
```

For the objective:

- convert components to a common unit or use explicit priorities;
- charge fixed costs once;
- link penalties to actual violations;
- avoid counting the same activity at aggregate and detailed levels;
- include revenue only for accepted or fulfilled activity.

## 7. Model-code-output mapping

Use a mapping when multiple layers can drift:

```text
symbol | math index | code key | source | output field
```

Keep it lightweight. Its purpose is to answer:

- Did code implement the intended model?
- Can each output field be derived?
- Can a result be replayed independently?

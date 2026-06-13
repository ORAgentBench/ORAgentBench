# Evidence and Hypothesis Testing

## Contents

1. Diagnose mechanisms, not labels
2. Evidence strength
3. Build a hypothesis table
4. Design discriminating experiments
5. Use reduced cases correctly
6. Avoid common diagnostic traps

## 1. Diagnose mechanisms, not labels

`infeasible`, `unbounded`, `timelimit`, and checker rejection are observed
outcomes. They do not identify the defective requirement, data row, equation,
index loop, or serialization rule.

Use this chain:

```text
symptom -> localized evidence -> mechanism -> source defect -> repair
```

Example:

```text
infeasible
-> IIS repeatedly contains demand[p,t], capacity[r,t], eligibility[p,r]
-> mandatory demand has no reachable qualified capacity in period t
-> a join dropped one valid eligibility row
-> repair join key and add coverage assertion
```

The same IIS families could instead reflect genuinely impossible data. The
source defect is confirmed only after checking the underlying rows and intended
rule.

## 2. Evidence strength

### Strong evidence

- a minimal case that fails before and passes after one controlled change;
- an independently recomputed violation on exported decisions;
- a model-code row comparison showing the wrong index, sign, or bound;
- repeated IIS localization to the same keys plus a verified contradiction;
- a candidate solution fixed into the model and rejected by a specific rule;
- an objective component difference traced to exact exported rows;
- an ablation that changes the predicted outcome and no unrelated mechanism.

### Useful but incomplete evidence

- solver status;
- one IIS;
- presolve reductions;
- root bound and gap;
- traceback location;
- a large coefficient range;
- a warm-start rejection;
- a different solver result.

These facts narrow the search but rarely prove root cause alone.

### Weak evidence

- “this constraint looks suspicious”;
- changing many parameters and observing improvement;
- removing constraints until the model solves;
- increasing big-M until infeasibility disappears;
- accepting solver feasibility without output replay;
- assuming a timeout means the instance is infeasible.

## 3. Build a hypothesis table

Keep hypotheses mutually distinguishable where possible:

```text
rank | hypothesis | predicted evidence | existing support
     | contradiction | next test | repair if confirmed
```

Example for no incumbent:

| Hypothesis | Predicted evidence | Discriminating test |
|---|---|---|
| No feasible solution exists | Reduced coherent cases also fail; conflict emerges | Feasibility-only solve and IIS on reduced case |
| Feasibility is rare | LP solves, many nodes, no incumbent | Construct and validate a domain heuristic |
| Root dominates | Few/no nodes, most time in root LP | Compare root statistics after sparse/tighter formulation |
| Symmetry dominates | Equivalent choices and repetitive tree | Add one valid symmetry break and compare matched runs |
| Warm start is invalid | Start rejected or violates named rules | Validate and fix the start before adding it |

Update the ranking after each experiment. Do not preserve an attractive theory
when new evidence contradicts it.

## 4. Design discriminating experiments

A good diagnostic experiment:

- changes one mechanism;
- has a predicted result under each leading hypothesis;
- uses the same input keys and conventions;
- runs cheaply enough to repeat;
- avoids becoming an accidental production repair.

### Objective removal

Replace the objective with zero in a diagnostic copy.

- Feasible quickly: optimization/proof may be difficult, while feasibility is
  accessible.
- Still no solution: feasibility structure remains the main concern.
- Do not conclude the original objective was wrong; it may only guide search
  poorly.

### Integrality relaxation

Relax selected integer variables.

- LP infeasible: investigate fundamental balances, bounds, and data.
- LP feasible but MIP infeasible: inspect discrete logic, parity, setup,
  assignment, sequencing, and activation.
- LP feasible with a very weak bound: formulation strength may be poor.

### Rule-family ablation

Disable one family in a disposable diagnostic model.

- Feasibility after removal localizes interaction with that family.
- It does not prove the family is incorrect.
- Inspect what now violates the omitted business rule.

### Candidate fixing

Fix variables to a known or hand-built candidate.

- Rejection localizes which modeled rules disagree with the candidate.
- Acceptance followed by downstream rejection localizes extraction or contract
  mismatch.

### Presolve comparison

Run presolve on and off under a short matched budget.

- A status change may expose numerical or formulation sensitivity.
- A runtime change identifies where effort is spent.
- Do not disable presolve permanently solely because a tiny diagnostic run is
  faster.

## 5. Use reduced cases correctly

A reduced case must preserve the suspected mechanism. Randomly taking the first
rows can remove a capacity bottleneck, time chain, path, scenario, or coupling
constraint.

Construct a coherent slice:

- repeated IIS entities plus their linked capacity/resources;
- one route and all required predecessor/successor nodes;
- one inventory item and enough periods to preserve state transitions;
- one schedule conflict and all machines/jobs involved;
- one scenario bundle preserving nonanticipativity;
- one flow commodity and the relevant cut.

Keep a mapping to original IDs. If the reduced case does not fail, ask whether
the mechanism required interactions that were removed.

## 6. Avoid common diagnostic traps

- Do not fix the line that raised `KeyError` without checking why the key was
  absent.
- Do not interpret every IIS member as defective.
- Do not increase all time limits before knowing whether time is spent in
  parsing, construction, root, or tree search.
- Do not compare two formulations with different data, seeds, or budgets.
- Do not call a solution “bad” only because the gap is large; compare decision
  quality and objective components.
- Do not call an evaluator wrong until its convention is reproduced
  independently.
- Do not weaken a hard rule to make a test pass.
- Do not retain diagnostic bounds, slacks, or disabled constraints without a
  business interpretation.

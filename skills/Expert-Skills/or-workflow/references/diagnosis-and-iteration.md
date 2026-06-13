# Diagnosis Triage and Iteration

## Contents

1. Triage the outcome
2. Decide whether to escalate
3. Preserve workflow state
4. Resume after repair
5. Iterate economically

## 1. Triage the outcome

Classify the earliest visible failure:

- execution, environment, data, key, or solver API;
- infeasible or unbounded;
- no incumbent within the budget;
- feasible but weak, slow, or numerically suspicious;
- extraction, serialization, checker, or integration rejection.

Confirm solver status and incumbent availability before interpreting objective,
bound, or gap. Fix an obvious path, column, type, or API defect before changing
the mathematical model.

## 2. Decide whether to escalate

Handle a defect locally when:

- one cause is directly evidenced;
- the repair does not alter model semantics;
- the same failing case can immediately verify it.

Use `or-diagnosis-repair` when:

- several layers could explain the symptom;
- infeasibility needs IIS or reduced-case analysis;
- unboundedness needs improving-direction localization;
- no-incumbent or poor-quality behavior needs search telemetry;
- numerical behavior is sensitive or suspicious;
- exported decisions disagree with downstream interpretation;
- an initial repair fails or introduces another symptom;
- the proposed repair changes a hard rule, objective, state convention, or
  allowed violation.

The specialized skill supplies evidence collection, hypothesis ranking,
discriminating experiments, PySCIPOpt instrumentation, and repair regression.

## 3. Preserve workflow state

Before diagnosis, retain:

- original decision brief and acceptance criterion;
- data snapshot or fingerprint;
- model specification and assumptions;
- exact failing command, parameters, seed, and budget;
- failing output and downstream error;
- best previously validated solution.

This prevents a diagnostic experiment from silently becoming the new
production definition.

## 4. Resume after repair

Return from diagnosis only when the repair has:

- a supported failure mechanism;
- a targeted regression on the original case;
- model-code consistency;
- no unjustified weakening of hard requirements;
- validated in-memory decisions;
- validated serialized output when output is consumed externally.

Then continue the workflow:

```text
repair verified -> compare solution quality -> improve if valuable
                -> validate -> communicate
```

If the repair changes requirements or assumptions, update the model brief
before final solving.

## 5. Iterate economically

For each significant improvement retain:

```text
evidence -> hypothesis -> change -> comparable result
```

Compare variants using consistent data, budgets, validation, and solver
settings. Stop when the result meets practical acceptance, further improvement
has low decision value, or validation and delivery are now more valuable than
additional search.

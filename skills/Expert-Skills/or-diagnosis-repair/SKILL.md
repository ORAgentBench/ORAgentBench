---
name: or-diagnosis-repair
description: Diagnose and repair failed or unreliable operations-research implementations using evidence rather than symptom lists. Use when optimization code crashes, data and tuple keys disagree, a solver reports infeasible or unbounded, no incumbent is found, solution quality or runtime is poor, numerical behavior is suspicious, or exported decisions fail a checker or downstream system. Supports solver-agnostic diagnosis with reusable PySCIPOpt instrumentation for collecting model, search, IIS, solution, and artifact evidence.
---

# OR Diagnosis and Repair

## Purpose

Find the earliest layer where intended behavior and observed behavior diverge,
then make the smallest justified repair. Treat a failed OR run as a chain:

```text
decision intent
  -> data interpretation
  -> mathematical model
  -> solver implementation
  -> search process
  -> solution extraction
  -> serialized output
  -> downstream interpretation
```

A symptom at the end of the chain may originate much earlier. Do not repair the
most visible symptom until evidence identifies the failing layer.

When this skill is invoked from `or-workflow`, preserve the original decision
brief, model assumptions, and acceptance criterion. Return to that workflow
after the repair regression passes; this skill does not replace final solution
validation and delivery.

## Diagnostic standard

Maintain four separate fields:

```text
observation | hypothesis | discriminating test | repair if confirmed
```

- **Observation**: directly reproducible fact, log entry, model statistic,
  constraint violation, data row, or output difference.
- **Hypothesis**: a mechanism that could produce the observation.
- **Discriminating test**: a small experiment whose outcomes separate competing
  hypotheses.
- **Repair**: a change justified by the result, not by the original symptom.

Use confidence labels when several explanations remain plausible. Never present
solver status, one IIS, or one traceback line as a complete root-cause proof.

## 1. Preserve the failure

Before editing:

1. Reproduce the exact command, environment, inputs, parameters, seed, time
   limit, output path, and external checker invocation.
2. Save the first meaningful traceback and the complete solver status.
3. Preserve the failing output and a compact input fingerprint.
4. Record whether the failure is deterministic.
5. Establish the expected behavior or acceptance criterion.

If the run cannot be reproduced, first compare environment, working directory,
dependency versions, data snapshot, random seed, and resource limit.

## 2. Instrument before theorizing

For PySCIPOpt models, prepare construction assertions and call the evidence
helper after the `Model` has been built:

```python
from scip_evidence import solve_with_evidence

summary = solve_with_evidence(
    model,
    artifact_dir="diagnostics/run_001",
    context={
        "input": "data/instance.json",
        "model_version": "candidate-a",
    },
    time_limit=60,
    gap_limit=0.02,
)
```

Resolve `scip_evidence.py` relative to this skill's `scripts/` directory, or
copy the helper into the target project when the project must be self-contained.
The helper records compact evidence and optional native SCIP artifacts without
changing the mathematical formulation. Supplied time, gap, and node limits can
change when the solve terminates, so record them as part of the experiment.

Wrap data loading, preprocessing, and model construction separately: the helper
cannot capture an exception that occurs before it receives the built model.

Instrument model construction as well:

- name variables and constraints by rule family and business key;
- count expected and created index tuples;
- assert required keys and finite numeric parameters;
- record objective components separately;
- keep extraction and independent validation outside model construction;
- retain enough identifiers to map solver objects back to source rows.

Read
[references/pyscipopt-instrumentation.md](references/pyscipopt-instrumentation.md)
before adding or adapting PySCIPOpt debug code.

## 3. Locate the earliest failing layer

Check layers in order.

### A. Execution and environment

Evidence includes traceback type, failing line, import/version report, current
working directory, resolved paths, and solver availability.

Repair path, dependency, API, or runtime issues before changing equations.

### B. Data contract

Evidence includes actual columns, types, nulls, units, duplicate keys, join
coverage, sparse eligibility, and aggregate feasibility bounds.

Compare what the code read with what the formulation assumes. A `KeyError` may
be a tuple-order bug, but it may also reveal that preprocessing removed a valid
combination or created an invalid one.

### C. Model construction

Evidence includes original variable/constraint counts, family counts, missing
or duplicate names, bounds, coefficient ranges, generated index sets, and a
written `.cip`, `.lp`, or `.mps` model.

Compare:

```text
requirement -> equation -> code family -> created rows -> validation rule
```

### D. Mathematical status

Distinguish:

- proven infeasible;
- proven unbounded;
- infeasible-or-unbounded;
- limit/interrupt with no solution;
- limit/interrupt with an incumbent;
- optimal under the implemented model.

Status describes the implemented problem, not whether the implementation
matches reality.

### E. Search behavior

Use first-solution time, presolve reduction, root progress, nodes, LP
iterations, primal bound, dual bound, gap, heuristic activity, and numerical
warnings. Diagnose whether effort is spent on building/presolve, finding
feasibility, improving the incumbent, or proving a bound.

### F. Solution semantics and output

Validate in-memory decisions, then reload and validate serialized output. Trace
identifier mapping, omitted zeros, rounding, units, ordering, and state replay.
An accepted solver solution can still be an invalid operational artifact.

Read
[references/evidence-and-hypothesis-testing.md](references/evidence-and-hypothesis-testing.md)
for evidence strength, counterfactual tests, and diagnostic experiment design.

## 4. Follow the matching branch

### Code, schema, key, or API failure

Read [references/runtime-data-model-errors.md](references/runtime-data-model-errors.md).

Repair the earliest confirmed contract mismatch. Re-run the same failing case
before proceeding to solver-status diagnosis.

### Infeasible or infeasible-or-unbounded

Read
[references/infeasibility-and-unboundedness.md](references/infeasibility-and-unboundedness.md).

For an infeasible-or-unbounded status, first run a solver-supported
disambiguation experiment. Generate and interpret an IIS only after
infeasibility is established.

For proven infeasibility, use IIS as a localization tool. Group IIS rows by
named rule family and source key. Then test whether the conflict comes from:

- implementation drift;
- invalid or mutually inconsistent data;
- a correct but operationally impossible requirement set;
- a modeling omission or overstatement.

Do not remove an IIS constraint merely because it appears in the IIS.

### Unbounded

Inspect objective signs, effective bounds, balance equations, activation links,
resource creation/disposal, and beneficial cycles. Use temporary bounds or a
zero-objective feasibility run only as diagnostic experiments; replace them
with a valid business or physical mechanism in the final model.

### No incumbent

Read
[references/search-quality-and-numerics.md](references/search-quality-and-numerics.md).

Separate:

- build/presolve did not finish;
- root relaxation dominates;
- the root bound exists but feasibility is difficult;
- branch-and-bound explores many symmetric or weakly constrained choices;
- the supplied warm start is invalid or rejected.

Prefer a feasible-start experiment, coherent reduced instance, or
feasibility-first formulation before broad parameter tuning.

### Feasible but weak, slow, or suspicious

First validate semantics and objective components. Then distinguish:

- weak incumbent versus weak bound;
- intended trade-off versus missing objective term;
- genuinely binding rule versus accidentally over-tight constraint;
- hard combinatorial structure versus poor formulation;
- meaningful precision versus numerical noise.

### Checker, evaluator, or downstream rejection

Read
[references/output-and-evaluator-failures.md](references/output-and-evaluator-failures.md).

Treat the written artifact as the test subject. Reload it, reconstruct decisions,
replay state transitions, and recompute feasibility and objective using the
downstream convention.

## 5. Rank hypotheses

For each plausible cause record:

```text
rank | hypothesis | supporting evidence | contradicting evidence
     | next test | repair if confirmed
```

Prefer tests that:

- change one mechanism at a time;
- finish faster than a normal solve;
- preserve the failing keys or structure;
- produce clearly different outcomes under competing hypotheses;
- can be repeated after repair.

Useful tests include:

- tiny coherent sub-instance containing the failing keys;
- objective removed while constraints remain;
- integrality relaxed;
- one rule family disabled in a diagnostic copy;
- candidate solution fixed and checked;
- lower/upper aggregate feasibility bounds;
- presolve on/off comparison;
- warm start accepted/rejected check;
- output round-trip validation;
- data row or unit audit around repeated IIS keys.

Do not keep a diagnostic relaxation in the production model unless the
underlying requirement is genuinely soft.

## 6. Repair at the source

Choose the repair location deliberately:

- **data**: correct invalid source data or surface a business contradiction;
- **model**: change a mathematically incorrect or incomplete representation;
- **code**: align implementation with the approved model;
- **algorithm**: change formulation, start construction, decomposition, or
  search strategy;
- **output**: correct extraction, identifiers, precision, or schema;
- **checker**: fix it only when its contract is demonstrably wrong and it is in
  scope.

Record semantic changes such as equality-to-inequality, added shortage, changed
time convention, new disposal, larger big-M, or altered objective priorities.
A repair that only makes the solver return a solution is not sufficient.

## 7. Verify the repair

Use three levels:

1. **Targeted regression**: the original failure and minimal counterexample now
   behave as intended.
2. **Model validation**: solver status, in-memory feasibility, objective
   components, and boundary cases are correct.
3. **Artifact validation**: serialized output reloads and passes the real
   downstream interpretation.

Compare before and after:

```text
status | incumbent | objective | bound/gap | runtime
model size | violated rules | output acceptance | changed assumptions
```

Retain the smallest regression test that would catch the defect again.

## 8. Report conclusions accurately

Report:

- observed failure and reproduction command;
- evidence that localized the failure;
- hypotheses tested and outcomes;
- confirmed root mechanism, or remaining uncertainty;
- repair and why it addresses the mechanism;
- validation performed;
- effects on feasibility, objective meaning, runtime, and output contract.

Use `scripts/diagnose_scip_evidence.py` to turn the compact JSON emitted by
`scip_evidence.py` into an initial evidence-led report:

```bash
python scripts/diagnose_scip_evidence.py diagnostics/run_001/diagnostics.json
```

The generated leads are prompts for investigation, not automatic proof.

## Completion boundary

Finish only when:

- the original failure is reproduced or its nondeterminism is explained;
- the failing layer is supported by evidence;
- the repair preserves intended semantics;
- the original case and relevant boundary cases pass;
- the delivered artifact, not only the in-memory solution, is validated;
- unresolved uncertainty is stated.

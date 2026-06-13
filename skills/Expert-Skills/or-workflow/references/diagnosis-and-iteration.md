# Diagnosis and Iteration

## Contents

1. Classify the failure
2. Code and data errors
3. Infeasibility
4. Unboundedness
5. No solution within budget
6. Feasible but unsatisfactory
7. Output or integration failure
8. Iterate economically

## 1. Classify the failure

Separate:

- code/runtime error;
- data/schema error;
- model construction/API error;
- infeasible;
- unbounded;
- no solution found within the budget;
- feasible but low quality/slow;
- output, checker, or integration failure.

Fix the earliest blocking layer before tuning performance.

## 2. Code and data errors

Reproduce the exact failing command and inspect the first useful error.

Common causes:

- wrong path or environment;
- missing/renamed column;
- type or identifier mismatch;
- wrong tuple-key order;
- nonexistent sparse key;
- unsupported solver API;
- reading solution values without an incumbent;
- malformed output.

Fix the smallest confirmed cause and rerun the same test. Do not change
constraints to fix a parsing error.

## 3. Infeasibility

### Confirm the status

Distinguish proven infeasibility from infeasible-or-unbounded, timeout, unknown,
and no incumbent.

### Compare model and implementation

Check:

- domains and bounds;
- equality direction;
- eligibility and sparse keys;
- initial/terminal state;
- time indexing;
- activation logic;
- big-M values;
- fixed decisions.

### Check data and operational contradictions

Investigate likely causes:

- demand exceeds supply;
- local capacity shortage despite sufficient total capacity;
- no eligible resource/path;
- conflicting time windows or sequences;
- fixed commitments overlap;
- minimum requirements exceed maximum bounds;
- incompatible units;
- missing arcs, periods, or transitions;
- genuinely soft business preference modeled as hard.

Use IIS or conflict refinement when supported, but interpret it as a clue, not
proof that every reported row is wrong.

### Repair

- Fix code when it differs from the intended model.
- Update the model when it misrepresents the real rule.
- Surface contradictory data rather than silently changing it.
- Add slack only when violation is operationally allowed and its consequence is
  represented.

## 4. Unboundedness

Look for:

- beneficial variable with no effective upper bound;
- missing balance or conservation;
- unlimited sales/revenue;
- negative-cost cycle;
- wrong objective sign;
- free borrowing, disposal, inventory, or resource creation;
- activation not linked to activity;
- unrestricted variable used unintentionally.

Temporary diagnostic bounds may locate the direction but should not become the
final model without business justification.

## 5. No solution within budget

This does not imply infeasibility.

Consider:

- feasible-start heuristic;
- coherent reduced instance;
- tighter bounds and sparse domains;
- symmetry reduction;
- stronger formulation;
- decomposition;
- constraint programming;
- local search or large neighborhoods;
- a different solver/algorithm supported by the environment.

Also ask whether the target quality or proof requirement is realistic.

## 6. Feasible but unsatisfactory

Validate first, then diagnose:

- poor solution, strong bound: improve primal search;
- good solution, weak bound: strengthen formulation if proof matters;
- slow build/root: reduce scale or change formulation;
- numerical instability: rescale and tighten coefficients;
- good operational result: stop even if theoretical proof is incomplete, when
  the acceptance criterion permits it.

Evaluate the actual decision metrics, not only solver objective and gap.

## 7. Output or integration failure

Trace:

```text
solver decision -> extraction -> serialization -> downstream interpretation
```

Check schema, identifiers, units, rounding, duplicates, missing rows, ordering,
and state reconstruction. Reload the written output and validate that object.

An external checker can expose either an export bug or a missing model rule.
Determine which before changing the formulation.

## 8. Iterate economically

For a significant change, keep:

```text
evidence -> hypothesis -> change -> comparable result
```

Preserve the best valid solution. Avoid changing several major elements at once
unless urgency makes controlled comparison impractical.

Stop when expected improvement is smaller than the cost, risk, or time of
further work.

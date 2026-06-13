# Output and Evaluator Failures

## Contents

1. Treat output as a new input
2. Localize the divergence
3. Schema and identity failures
4. Precision and tolerance failures
5. Stateful and aggregate semantics
6. Objective disagreement
7. Decide what to repair
8. Regression tests

## 1. Treat output as a new input

Validation must start from the serialized artifact consumed downstream:

```text
solver variables
-> extraction
-> transformation
-> serialization
-> reload
-> downstream reconstruction
-> checks and scoring
```

Do not validate only the in-memory variable dictionary.

## 2. Localize the divergence

Compare at each boundary:

1. selected solver values;
2. extracted records before serialization;
3. reloaded records;
4. reconstructed decisions;
5. evaluator rule inputs;
6. evaluator violation or score.

Use stable identifiers to find the first mismatch. If in-memory and exported
records already differ, do not change the optimization model.

## 3. Schema and identity failures

Check:

- required columns and exact names;
- data types and null policy;
- duplicate primary keys;
- missing mandatory rows;
- extra unsupported rows;
- string/integer ID conversion;
- leading zeros and case;
- composite-key order;
- period indexing and timezone/date convention;
- whether zero decisions must be emitted;
- file encoding, delimiter, and quoting.

An output can parse successfully while representing different entities.

Build a round-trip assertion:

```text
number of decisions before write
number after read
unique key count
missing/extra keys
maximum value difference by key
```

## 4. Precision and tolerance failures

Potential mechanisms:

- integer values emitted as rounded floats incorrectly;
- continuous values rounded before balance reconstruction;
- displayed objective copied instead of recomputed;
- cumulative rounding across many rows;
- evaluator tolerance differs from solver tolerance;
- units converted after rounding.

Keep full internal precision. Apply formatting at the final boundary. Recompute
violations from the exact emitted values.

Do not raise checker tolerance to hide a meaningful operational violation.

## 5. Stateful and aggregate semantics

Replay in the exact event order used downstream:

- inventory: initial state, arrivals, production, demand, ending state;
- routes: depot departure, travel, service, load, windows, return;
- schedules: start, duration, setup, resource overlap, completion;
- batteries: charge/discharge efficiency and state timing;
- workforce: shift coverage, breaks, rest, carryover;
- finance: cash flow timing, borrowing, repayment, terminal balance.

For aggregate rules, compare grouping keys and units:

- per resource versus global;
- per period versus horizon total;
- nominal versus scenario-specific;
- source units versus output units.

## 6. Objective disagreement

Recompute components separately:

```text
component | solver expression | exported recomputation | evaluator value
```

Check:

- omitted fixed or penalty terms;
- double-counted records;
- sign and objective sense;
- scenario probabilities;
- scaling factors;
- time discounting;
- lexicographic priorities;
- constant offsets;
- use of rounded decisions;
- evaluator using a different feasible interpretation.

A matching total can conceal offsetting component errors. Compare components.

## 7. Decide what to repair

- Repair **extraction** when solver values map incorrectly to records.
- Repair **serialization** when records change during writing/reading.
- Repair **model** when the evaluator enforces a valid rule the model omitted.
- Repair **evaluator** only when its implemented contract contradicts the
  authoritative specification and evaluator changes are in scope.
- Repair **specification/communication** when two plausible conventions exist
  and no authority resolves them.

Do not alter objective coefficients merely to match a score produced from
different decision semantics.

## 8. Regression tests

Keep:

- schema validation;
- duplicate/missing ID test;
- output round-trip comparison;
- independent feasibility replay;
- objective component recomputation;
- boundary values near tolerances;
- one stateful sequence case;
- one invalid artifact that must be rejected.

The final test should invoke the same downstream entry point used in practice
when available.

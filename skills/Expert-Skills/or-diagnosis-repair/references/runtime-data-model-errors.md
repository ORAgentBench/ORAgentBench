# Runtime, Data, and Model-Construction Errors

## Contents

1. Find the earliest contract failure
2. Runtime and environment evidence
3. Data and schema evidence
4. Tuple-key and sparse-domain failures
5. Solver API and lifecycle failures
6. Model-construction audits
7. Repair verification

## 1. Find the earliest contract failure

A traceback identifies where execution stopped, not necessarily where invalid
state originated. Trace the value backward:

```text
failing operation
<- malformed key/value
<- preprocessing/join/index generation
<- source data or assumption
```

Fixing an exception with a default value can hide a modeling defect.

## 2. Runtime and environment evidence

Record:

- exact command and working directory;
- Python executable and environment;
- PySCIPOpt and SCIP versions;
- resolved input/output paths;
- first project frame in the traceback;
- exception type and offending value;
- whether the same run fails deterministically.

Interpretation examples:

- `FileNotFoundError`: wrong path, wrong working directory, missing staging
  step, or incorrect filename convention.
- `ImportError`: environment mismatch, optional dependency treated as required,
  or incompatible package version.
- API attribute error: wrong solver library/version or code copied from another
  interface.

Test path hypotheses by printing resolved absolute paths and directory entries,
not by adding several fallback directories.

## 3. Data and schema evidence

Inspect actual:

- field names and normalization;
- scalar types and parse failures;
- nulls, sentinels, and infinities;
- duplicate primary keys;
- join cardinality and unmatched keys;
- units and period basis;
- identifier preservation, including leading zeros;
- categorical values and whitespace/case;
- aggregate demand, supply, and capacity.

For each transformation, record before/after row counts and unmatched keys:

```text
source rows | unique keys | joined rows | unmatched left | unmatched right
```

Large row-count changes require explanation. A successful merge can still be
wrong if it is many-to-many.

## 4. Tuple-key and sparse-domain failures

For a failing access such as `x[i, j, t]`, compare:

- declared mathematical order;
- generated dictionary key order;
- loop order at creation;
- loop order at access;
- type of each key component;
- membership in the feasible sparse domain.

Add explicit diagnostics:

```python
key = (i, j, t)
if key not in x:
    raise KeyError(
        f"missing shipment key={key}; "
        f"i_type={type(i).__name__}, "
        f"eligible={key in feasible_keys}"
    )
```

Do not create all dense keys merely to eliminate `KeyError`; that may inflate
the model and admit impossible decisions. Correct the domain or the access.

## 5. Solver API and lifecycle failures

Common evidence:

- reading values before `optimize()`;
- reading values after a no-incumbent status;
- using another solver's `.X` convention;
- mixing expressions, variables, and Python booleans;
- passing nested tuples where flattened keys are expected;
- modifying a transformed model in an unsupported stage;
- using `sum()` where solver-native aggregation is needed at scale.

Verify the installed API with `inspect.signature()` or the official versioned
documentation. Do not rewrite the model based on remembered syntax.

## 6. Model-construction audits

Compare expected and actual family counts:

```text
family | expected key set | created count | missing | extra | duplicates
```

Audit:

- variable domains and finite bounds;
- constraint directions and right-hand sides;
- objective sense and component coefficients;
- empty sums;
- sparse eligibility;
- first/last period logic;
- initial and terminal state;
- fixed decisions;
- big-M derivation;
- duplicate or automatically named rows.

Write the model to `.cip`, `.lp`, or `.mps` and inspect a small set of rows for
specific source keys. Generated model text is stronger evidence than reading
the Python loop alone.

## 7. Repair verification

After repair:

1. Rerun the exact failing command and input.
2. Assert the affected schema/key/family count.
3. Inspect the generated row for the original failing key.
4. Continue through solve, extraction, and output validation.
5. Add a focused regression for the malformed path, row, key, or lifecycle
   state.

“The traceback disappeared” is only the first verification step.

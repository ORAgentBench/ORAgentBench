# Instructor Notes: IndustryOR_12

## Build Summary

Environment `IndustryOR_12` was built from
`datasets/IndustryOR_fixedV2.jsonl`, Hard id `12`, the fourth Hard row.

The original seed answer is not exposed in public files. The public task
preserves:

- fixed product setup activation costs,
- larger-or-equal-volume substitution,
- full demand satisfaction,
- total-cost minimization.

Synthetic expansion added:

- 9 months,
- 9 SKUs,
- 3 plants,
- 4 channels,
- plant-product qualification and campaign caps,
- regular and overtime labor capacity,
- resin-family capacity,
- inventory and warehouse capacity,
- terminal stock requirements,
- direct-fill and substitution-share service rules,
- contract exact-fulfillment windows.

## Reference Result

Command:

```bash
/opt/miniconda3/envs/or/bin/python evals/IndustryOR_12/scripts/solve_reference.py \
  --env-dir agent_envs/IndustryOR_12 \
  --output /private/tmp/IndustryOR_12_reference_solution.csv \
  --time-limit 120 \
  --quiet
```

Result:

- SCIP status: `2`
- objective: `693478.3983836112`
- best bound: `693258.2762270571`
- MIP gap: `0.0003174174668846277`
- evaluator objective: `693478.3983836111`
- feasible by evaluator: `true`

Objective components:

- production cost: `578656.2046449154`
- overtime premium: `0.0`
- setup cost: `107400.0`
- inventory holding cost: `6602.2595772203`
- substitution cost: `819.9341614754221`

Diagnostics:

- total demand units: `44575.0`
- total production units: `44424.99999999999`
- total substitution units: `355.0912295082`
- reference solution rows: `522` data rows plus header

## Evaluation

Use:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python \
  evals/IndustryOR_12/scripts/evaluate_solution.py \
  --solution /path/to/solution.csv \
  --env-dir agent_envs/IndustryOR_12 \
  --summary-only
```

The evaluator reconstructs feasibility and objective from public data only.
There are no hidden business rules beyond those documented in the public
problem statement and data tables.

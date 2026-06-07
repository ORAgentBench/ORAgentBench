# Instructor Notes

Environment: `IndustryOR_3`

Source skeleton: `data/IndustryOR_fixedV2.jsonl` id 3, the hard foldable-table
production, outsourcing, inventory, backorder, hiring, firing, and overtime
planning problem.

## Public/Private Boundary

Public task files are under `agent_envs/IndustryOR_3`. Hidden reference and
evaluation files are under `evals/IndustryOR_3`.

Do not expose this file, `REFERENCE_MODEL.md`, `DIFFICULTY_ANALYSIS.md`, or
reference solution outputs to blind agents.

## Reference Validation

Command used:

```bash
/opt/miniconda3/envs/or/bin/python evals/IndustryOR_3/scripts/solve_reference.py --env-dir agent_envs/IndustryOR_3 --output /private/tmp/IndustryOR_3_reference_solution.csv --time-limit 120 --quiet
```

Reference status:

- SCIP status: 2
- objective / evaluated profit: 37,636,941.402526826
- best bound: 37,654,758.62097401
- MIP gap: 0.0004733970876273183
- positive solution rows including header: 615
- model size after update: 1,608 variables, 204 binaries, 312 integer variables,
  1,746 constraints

Evaluator confirmation:

```bash
/opt/miniconda3/envs/or/bin/python evals/IndustryOR_3/scripts/evaluate_solution.py --solution /private/tmp/IndustryOR_3_reference_solution.csv --env-dir agent_envs/IndustryOR_3 --summary-only
```

Result:

```json
{
  "error_count": 0,
  "errors": [],
  "feasible": true,
  "profit": 37636941.402526826
}
```

Objective components from the reference run:

- revenue: 202,517,872.0
- total cost: 164,880,930.59747317
- regular wages: 61,281,600.0
- raw material: 41,178,377.49139589
- outsourcing: 42,684,115.53172935
- plant overhead: 13,800,000.0
- setup: 1,847,000.0
- supplier fixed: 747,000.0
- holding: 1,302,837.5743479487
- firing: 2,040,000.0
- hiring, overtime wages, and backorder cost: 0.0 in the reference incumbent


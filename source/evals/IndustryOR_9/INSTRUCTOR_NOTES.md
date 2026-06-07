# Instructor Notes

Environment: `IndustryOR_9`

Source skeleton: `datasets/IndustryOR_fixedV2.jsonl` id 9, the hard Haus Toys
product-mix problem with wood and steel resource limits plus truck/train,
boat/airplane, and boat/train logical constraints.

## Public/Private Boundary

Public task files are under `agent_envs/IndustryOR_9`. Hidden reference and
evaluation files are under `evals/IndustryOR_9`.

Do not expose this file, `REFERENCE_MODEL.md`, `DIFFICULTY_ANALYSIS.md`, or
reference solution outputs to blind agents.

## Reference Validation

Command used:

```bash
/opt/miniconda3/envs/or/bin/python evals/IndustryOR_9/scripts/solve_reference.py --env-dir agent_envs/IndustryOR_9 --output /private/tmp/IndustryOR_9_reference_solution.csv --time-limit 120 --quiet
```

Reference status:

- SCIP status: 2
- objective / evaluated profit: 437,498.139877175
- best bound: 437,498.1398771899
- MIP gap: 2.5544956370610414e-14
- positive solution rows including header: 363
- model size after update: 1,620 variables, 312 binaries, 2,352 constraints
- active families: `AIRPLANE`, `BOAT`, `TRAIN`
- launched products: `BOAT_RESCUE`, `PLANE_GLIDER`, `PLANE_STUNT`,
  `TRAIN_CARGO`, `TRAIN_CLASSIC`
- total in-house production: 77,650.5 units
- total outsourcing: 1,734.5 units

Evaluator confirmation:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python evals/IndustryOR_9/scripts/evaluate_solution.py --solution /private/tmp/IndustryOR_9_reference_solution.csv --env-dir agent_envs/IndustryOR_9 --summary-only
```

Result:

```json
{
  "error_count": 0,
  "errors": [],
  "feasible": true,
  "profit": 437498.139877175
}
```

Objective components from the reference run:

- revenue: 7,418,667.5200000005
- total cost: 6,981,169.3801228255
- material cost: 2,162,149.0981
- labor cost: 1,278,449.6534006034
- plant overhead: 2,448,000.0
- setup: 429,000.0
- launch: 374,000.0
- outsourcing: 101,291.22
- supplier fixed: 22,000.0
- holding: 161,508.31322222215
- backorder: 4,771.095400000156

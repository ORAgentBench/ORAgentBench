# Instructor Notes

Environment: `IndustryOR_6`

Source skeleton: `datasets/IndustryOR_fixedV2.jsonl` id 6, the hard quarterly
production, inventory, and delivery-delay scheduling problem with product I
unavailable in quarter 2.

## Public/Private Boundary

Public task files are under `agent_envs/IndustryOR_6`. Hidden reference and
evaluation files are under `evals/IndustryOR_6`.

Do not expose this file, the hidden reference formulation, difficulty notes, or
reference solution outputs to blind agents.

## Reference Validation

Command used:

```bash
/opt/miniconda3/envs/or/bin/python evals/IndustryOR_6/scripts/solve_reference.py --env-dir agent_envs/IndustryOR_6 --output /private/tmp/IndustryOR_6_reference_solution.csv --time-limit 120 --quiet
```

Reference status:

- SCIP status: 2
- objective / evaluated total cost: 11,172,635.138271242
- best bound: 11,167,345.085167991
- MIP gap: 0.0004734830268579053
- positive solution rows including header: 377
- model size after update: 1,032 variables, 160 binaries, 1,122 constraints

Evaluator confirmation:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python evals/IndustryOR_6/scripts/evaluate_solution.py --solution /private/tmp/IndustryOR_6_reference_solution.csv --env-dir agent_envs/IndustryOR_6 --summary-only
```

Result:

```json
{
  "error_count": 0,
  "errors": [],
  "feasible": true,
  "total_cost": 11172635.138271242
}
```

Objective components from the reference run:

- conversion: 3,414,478.8146904814
- overtime: 525,349.6043023653
- material: 2,236,550.0722222226
- cell fixed: 2,072,000.0
- setup: 665,500.0
- subcontract: 1,958,777.1873638367
- supplier fixed: 190,000.0
- holding: 109,979.4596923371
- delay: 0.0


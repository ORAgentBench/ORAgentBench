# Instructor Notes

This environment is intended for blind agentic optimization evaluation. Do not
mount `evals/industrial_supply_planning/` into the agent sandbox.

## Hidden Evaluation Command

From `agent_envs/industrial_supply_planning`:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/industrial_supply_planning/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

## Reference Solver Command

From the repository root:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python evals/industrial_supply_planning/scripts/solve_reference.py --quiet --write /tmp/industrial_supply_reference_solution.csv
```

The reference solver defaults to `SCIP relative gap = 0.0005`.

## Reference Optimum

The current SCIP reference optimum is:

```json
{
  "objective": 23263107.110406,
  "positive_rows": 603,
  "solver": "pyscipopt",
  "status": "OPTIMAL",
  "mip_gap_target": 0.0005,
  "total_shortage_tons": 0.0,
  "variables": 1410,
  "binary_variables": 330,
  "constraints": 1719
}
```

The evaluator reports the following cost breakdown for the reference solution:

```json
{
  "dc_to_customer_fixed": 224000.0,
  "dc_to_customer_transport": 2135576.594914,
  "fixed_operating": 1715000.0,
  "inventory_holding": 97885.502349,
  "overtime_conversion": 0.0,
  "plant_to_dc_fixed": 252600.0,
  "plant_to_dc_transport": 2201602.897172,
  "product_setup": 331100.0,
  "raw_material": 5644821.655022,
  "regular_conversion": 10530520.46095,
  "shortage": 0.0,
  "startup": 130000.0
}
```

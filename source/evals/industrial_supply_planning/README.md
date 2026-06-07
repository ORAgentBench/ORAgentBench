# Industrial Supply Planning Agent Environment

This environment is a classic industrial operations research benchmark:
multi-period production, raw-material procurement, inventory, and distribution
planning for a regional bulk-materials manufacturer.

The setting is representative of cement, aggregates, industrial chemicals, and
other heavy products where plants procure raw materials, make multiple product
grades, feed regional depots, and serve large contract customers. The instance
also includes exception-rule tables for product qualification, take-or-pay raw
material contracts, shelf-life inventory caps, route-product exclusions, and
customer-specific sourcing commitments. The data are anonymized but designed to
preserve the structure of a realistic monthly sales-and-operations-planning
problem.

## Agent Goal

An agent should explore the data files, infer the planning problem, formulate a
mathematical optimization model, solve the instance with `PySCIPOpt` using
`SCIP relative gap = 0.0005`, and submit a feasible plan.

Expected deliverables:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: business problem and data dictionary.
- `data/*.csv`: products, plants, raw materials, depots, customers, lanes, demand, policy data, and exception-rule tables.
- `data/config.json`: objective, tolerances, and solution-schema metadata.
- `submissions/solution_template.csv`: required solution format.

## Evaluation Layout

Evaluation files are intentionally not stored in this public environment. For a
benchmark run, keep the agent sandbox mounted only at this directory and run the
hidden checker from the repository-level sibling directory:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/industrial_supply_planning/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

The hidden reference solver and reference formulation are also under
`../../evals/industrial_supply_planning/`. The reference solver uses
`PySCIPOpt` with `SCIP relative gap = 0.0005` by default.

med
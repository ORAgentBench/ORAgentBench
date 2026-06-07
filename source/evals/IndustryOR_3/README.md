# IndustryOR_3 Agent Environment

This environment expands `data/IndustryOR_fixedV2.jsonl` record `id=3`, the
foldable-table production and workforce planning problem, into a realistic
industrial S&OP benchmark.

The original hard problem has one table product, six months, one aggregate
workforce, inventory, outsourcing, hiring, firing, overtime, and backorders.
This environment keeps that structural core but increases scale and modeling
difficulty:

- 12 planning months,
- 5 foldable-table SKUs,
- 3 production plants with plant-specific workforce policies,
- 3 outsourcing suppliers with activation and product qualification rules,
- 6 sales channels with service-level rules,
- 360 monthly demand rows,
- setup, availability, warehouse, terminal-stock, and special fulfillment-window
  constraints.

All instance data are synthetic and anonymized. The business rules are designed
to resemble furniture manufacturing S&OP decisions while remaining small enough
for local SCIP.

## Agent Goal

An agent should inspect the public data, formulate the mathematical optimization
model, solve the instance with `PySCIPOpt` using `SCIP relative gap = 0.0005`, and submit:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: complete business problem and data dictionary.
- `data/*.csv`: products, plants, suppliers, demand, workforce, service, and
  policy tables.
- `data/config.json`: tolerances, labor constants, and solution schema.
- `data/source/provenance.json`: source-record and transformation notes.
- `submissions/solution_template.csv`: required solution format.

## Evaluation Layout

Evaluation files are intentionally stored outside the public environment. For a
benchmark run, keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/IndustryOR_3/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

The hidden reference solver and reference formulation are under
`../../evals/IndustryOR_3/`. The reference solver uses `PySCIPOpt` with
`SCIP relative gap = 0.0005`.


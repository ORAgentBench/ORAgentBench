# IndustryOR_6 Agent Environment

This environment expands `datasets/IndustryOR_fixedV2.jsonl` record `id=6`, the
quarterly production-inventory-delay scheduling problem.

The original hard problem has three products, four quarters, no starting
inventory, a 150-unit ending inventory target for each product, 15,000
production hours per quarter, product I unavailable in quarter 2, inventory
holding cost, and delivery-delay compensation. This environment keeps that
mathematical core and increases scale and realism:

- 8 planning quarters,
- 6 finished products,
- 3 production cells,
- 4 customer segments,
- 3 subcontract suppliers,
- 192 demand rows,
- material procurement, setup, availability, subcontracting, service,
  warehouse, and terminal-stock constraints.

All instance data are synthetic and anonymized. The product I quarter-2
production ban from the seed problem is preserved explicitly in
`data/product_quarter_overrides.csv`.

## Agent Goal

An agent should inspect the public data, formulate the mathematical optimization
model, solve the instance with `PySCIPOpt` using `SCIP relative gap = 0.0005`, and submit:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: complete business problem and data dictionary.
- `data/*.csv`: products, cells, customers, suppliers, demand, material, and
  rule tables.
- `data/config.json`: tolerances, solver requirement, and solution schema.
- `data/source/provenance.json`: source-record and transformation notes.
- `submissions/solution_template.csv`: required solution format.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/IndustryOR_6/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```


# Agent Brief: Foldable Table Monthly Fulfillment Plan (Easy)

You are an optimization agent helping a foldable-table manufacturer choose a
one-month fulfillment plan.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. Then implement and solve the model with `PySCIPOpt`
using SCIP relative gap `0.0005`.

This easy-plus variant keeps the same business setting as `IndustryOR_3`, but it
is still a single-month aggregate planning problem. The plan now includes shared
material availability, an aggregate outsourcing ceiling, product-level supplier
lot rules, and channel contract commitments. A direct MIP should still solve
quickly, but a plain continuous LP will miss several operating rules.

## What To Inspect

Read `PROBLEM_STATEMENT.md` and every file under `data/`.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,product,channel,quantity
```

Allowed variables are `production`, `outsourcing`, `sales`, and `inventory`.
Use a blank `channel` for every variable except `sales`.

# Agent Brief: Foldable Table S&OP Workforce Plan (Medium)

You are an optimization agent helping a foldable-table manufacturer build an
8-month sales-and-operations plan.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. The model should identify the planning sets, data
parameters, decision variables, profit objective, workforce, production,
outsourcing, inventory, backorder, warehouse, and service rules that are needed
for this simplified packet.

After the model is written, implement and solve it with `PySCIPOpt`. Use SCIP
relative gap `0.0005`. The intended solution is a direct MIP; no decomposition
or custom heuristic should be needed.

The company makes four foldable table SKUs across two plants. It can hire and
fire workers monthly, run overtime, outsource finished tables to qualified
suppliers, carry product inventory, and backorder demand by sales channel. The
goal is to maximize net profit while satisfying the visible business rules in
the public tables.

This medium variant keeps the same business setting as `IndustryOR_3` but
removes the premium SKU, one plant, one supplier, four planning months, and two
sales channels. The remaining setup, supplier-use, inventory, warehouse, and
service-level interactions are still active.

## What To Inspect

Start with `PROBLEM_STATEMENT.md`, then inspect every file under `data/`.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,product,plant,supplier,channel,quantity
```

Allowed variables are `workforce`, `hire`, `fire`, `regular_production`,
`overtime_production`, `setup`, `supplier_use`, `outsourcing`, `sales`,
`backorder`, and `inventory`. Use blank fields where a dimension does not
apply. `setup` and `supplier_use` are binary. Workforce, hire, and fire are
integer worker counts.

# Agent Brief: Foldable Table S&OP Workforce Plan

You are an optimization agent helping a foldable-table manufacturer build a
12-month sales-and-operations plan.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- sets and indices,
- all parameters read from the data files,
- decision variables, including binary setup and supplier-use variables,
- objective function,
- workforce, production, outsourcing, inventory, backorder, and service
  constraints,
- all exception and policy constraints from the rule tables.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`. Do not skip directly to an
ad hoc heuristic, a spreadsheet calculation, or a non-SCIP/PySCIPOpt solver.

The company makes five foldable table SKUs across three plants. It can hire and
fire workers monthly, run overtime, outsource finished tables to qualified
suppliers, carry product inventory, and backorder demand by sales channel. The
goal is to maximize net profit over the year while satisfying workforce,
capacity, supplier, service, warehouse, and terminal-stock rules.

Several realistic business rules are encoded as data tables rather than prose
only. They are binding constraints:

- plant-product qualification months, setup costs, minimum campaign batches,
  and monthly campaign caps,
- plant-specific workforce balance, monthly hire/fire caps, and workforce
  bounds,
- plant-month availability factors for holiday, maintenance, and peak overtime
  windows,
- supplier monthly activation, total capacity, product capacity, qualification,
  and fixed-use cost rules,
- product-specific maximum horizon outsourcing share,
- channel-product monthly backorder caps and horizon fill-rate commitments,
- special in-month fulfillment windows for education, events, and hospitality
  contracts,
- warehouse space capacity and product-specific terminal minimum inventory,
- zero ending backorders for every channel-product pair.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/months.csv`
- `data/products.csv`
- `data/plants.csv`
- `data/plant_product_parameters.csv`
- `data/plant_month_availability.csv`
- `data/outsourcing_suppliers.csv`
- `data/supplier_month_capacity.csv`
- `data/supplier_product_terms.csv`
- `data/channels.csv`
- `data/demand.csv`
- `data/initial_inventory.csv`
- `data/warehouse_capacity.csv`
- `data/service_rules.csv`
- `data/fulfillment_windows.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,product,plant,supplier,channel,quantity
workforce,2026-01,,P_NORTH,,,520
hire,2026-01,,P_NORTH,,,0
fire,2026-01,,P_NORTH,,,0
regular_production,2026-01,TBL_STD,P_NORTH,,,1000
overtime_production,2026-01,TBL_STD,P_NORTH,,,0
setup,2026-01,TBL_STD,P_NORTH,,,1
supplier_use,2026-01,,,S_FAST,,1
outsourcing,2026-01,TBL_STD,,S_FAST,,500
sales,2026-01,TBL_STD,,,C_RETAIL,1200
backorder,2026-01,TBL_STD,,,C_RETAIL,0
inventory,2026-01,TBL_STD,,,,8000
```

Rows with zero quantities are allowed. The evaluator ignores tiny numerical
noise. `setup` and `supplier_use` rows are binary and must be reported in the
same `quantity` column as `0` or `1`. Workforce, hire, and fire quantities are
integer worker counts.

## Success Criteria

- Workforce balances from the initial plant workforce through all months.
- Hiring, firing, and end-of-month workforce stay within plant limits.
- Regular labor hours and overtime labor hours respect plant workforce,
  availability, and productivity-adjusted labor requirements.
- Plant-product production respects qualification months, setup binaries,
  minimum campaign batches, and monthly campaign caps.
- Supplier outsourcing respects supplier activation, supplier total capacity,
  product-level capacity, product qualification, and allowed-product rules.
- Product-level outsourcing share stays under the horizon cap.
- Finished-goods inventory balances exactly by product.
- Channel-product backorders balance exactly by month.
- Monthly channel-product backorders stay under service caps.
- Special fulfillment-window minimums are met.
- Horizon fill-rate commitments are met.
- Ending inventory meets product terminal targets.
- Ending backorders are zero for every channel-product pair.
- Warehouse space limits are respected.
- Net profit is as high as possible.

Additional real operating rules are published in `promotion_commitments.csv`, `warehouse_zone_capacity.csv`, and `family_changeover_budget.csv`. Promotion windows require direct sales in the campaign month, warehouse zones cap selected product-family inventory, and plant-month tooling budgets limit simultaneous active campaigns within a family.

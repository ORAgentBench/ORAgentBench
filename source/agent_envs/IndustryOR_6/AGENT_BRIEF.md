# Agent Brief: Contract Assembly Production Plan

You are an optimization agent helping a contract manufacturing plant build an
eight-quarter production, inventory, subcontracting, and delivery plan.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- sets and indices,
- parameters read from each data file,
- decision variables, including binary setup and supplier-use variables,
- objective function,
- production capacity, material, inventory, backlog, service, and terminal
  constraints,
- all exception-rule constraints from the special business-rule tables.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`. Do not skip directly to an
ad hoc heuristic, pure-Python search, spreadsheet calculation, or non-SCIP
solver.

The source hard problem had three products, four quarters of contract
reservations, no initial inventory, quarter production-hour capacity, one
equipment-change ban for product I in quarter 2, inventory holding costs,
delivery-delay compensation, and ending stock targets. This environment keeps
that structure but expands it to six products, three production cells, four
customer segments, subcontracting, material procurement, service windows, and
warehouse capacity.

Several realistic business rules are encoded as data tables rather than prose
only. They are binding constraints:

- cell-product qualification dates, setup costs, minimum campaign batches, and
  quarterly campaign caps,
- quarter-specific production overrides, including the seed rule that `PROD_I`
  cannot be produced in `2026Q2`,
- regular and overtime production-hour capacity by cell and quarter,
- material bill-of-materials and quarterly material supply limits,
- subcontractor activation, minimum-use, total capacity, product capacity, and
  product qualification rules,
- product-level subcontracting share caps,
- product inventory balance and warehouse space limits,
- customer-product backlog balance, monthly backlog caps, horizon fill-rate
  commitments, and special fulfillment windows,
- product-specific terminal inventory targets and zero terminal backlog.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/quarters.csv`
- `data/products.csv`
- `data/customers.csv`
- `data/demand.csv`
- `data/production_cells.csv`
- `data/cell_product_parameters.csv`
- `data/quarter_cell_availability.csv`
- `data/product_quarter_overrides.csv`
- `data/materials.csv`
- `data/material_bom.csv`
- `data/material_supply.csv`
- `data/subcontract_suppliers.csv`
- `data/supplier_quarter_capacity.csv`
- `data/supplier_product_terms.csv`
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
variable,quarter,product,cell,supplier,customer,material,quantity
regular_production,2026Q1,PROD_I,CELL_A,,,,1000
overtime_production,2026Q1,PROD_II,CELL_B,,,,0
setup,2026Q1,PROD_I,CELL_A,,,,1
procure_material,2026Q1,,,,,STEEL_KIT,1000
supplier_use,2026Q1,,,SUB_FAST,,,1
subcontract,2026Q1,PROD_I,,SUB_FAST,,,500
ship,2026Q1,PROD_I,,,C_DOMESTIC,,1200
backlog,2026Q1,PROD_I,,,C_DOMESTIC,,0
inventory,2026Q1,PROD_I,,,,,150
```

Rows with zero quantities are allowed. The evaluator ignores tiny numerical
noise. `setup` and `supplier_use` rows are binary and must be reported in the
same `quantity` column as `0` or `1`.

## Success Criteria

- Cell-product production respects capability rows, qualification quarters,
  setup binaries, minimum batch sizes, caps, and override rules.
- Regular and overtime production respect quarterly cell hour capacities.
- Material procurement equals in-house bill-of-materials consumption and
  respects quarterly supply limits.
- Subcontracting respects supplier activation, supplier total capacity, minimum
  use, product capacity, product qualification, and allowed-product rules.
- Product-level subcontracting share caps are respected.
- Product inventory balances exactly across quarters.
- Warehouse space capacity is respected.
- Customer-product backlog balances exactly across quarters.
- Customer-product quarterly backlog caps, horizon fill rates, fulfillment
  windows, and zero terminal backlog are satisfied.
- Product-specific terminal inventory targets are satisfied.
- Total cost is as low as possible.

Certification realism is published in `customer_certification_rules.csv`, `cell_certification_capacity.csv`, and `supplier_customer_eligibility.csv`. Some customer-product demand must be backed by certified in-house cells or qualified subcontractors, and audited certification capacity limits selected product families by quarter.

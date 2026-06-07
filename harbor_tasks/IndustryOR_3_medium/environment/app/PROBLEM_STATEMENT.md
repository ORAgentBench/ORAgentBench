# Agent Brief: Foldable Table S&OP Workforce Plan (Medium)

You are an optimization agent helping a foldable-table manufacturer build an
8-month sales-and-operations plan.

# Problem Statement

## Industrial Context

A manufacturer of foldable tables is planning production, outsourcing, and
workforce actions for January through August 2026. This task is a medium
variant of the same furniture S&OP scenario used by `IndustryOR_3`: fewer
entities and a shorter horizon, but still a realistic monthly planning packet.

The company sells four table SKUs through four channels and operates two plants.
The planning team must decide monthly workforce levels and workforce actions,
regular and overtime production, plant-product setup decisions, supplier
activation, outsourced quantities, fulfilled sales, backorders, and ending
inventory.

The objective is to maximize total net profit. Revenue comes from fulfilled
sales. Costs include regular wages, overtime labor, in-house materials, hiring,
firing, plant overhead, setup, outsourced units, supplier activation, inventory
holding, and backorders.

## Data Dictionary

The public `data/` directory contains the same table families as the hard task,
but with fewer rows:

- `config.json`: labor constants, tolerances, solver gap, and required schema.
- `months.csv`: chronological planning periods.
- `products.csv`: SKU economics, space use, terminal-stock targets, and
  outsourcing share limits.
- `channels.csv`: channel revenue and backorder multipliers.
- `plants.csv`: workforce bounds, action limits, labor efficiency, and overhead.
- `plant_product_parameters.csv`: plant-product qualification, batch, capacity,
  and setup data.
- `plant_month_availability.csv`: monthly regular and overtime capacity factors.
- `outsourcing_suppliers.csv`: supplier fixed activation data.
- `supplier_month_capacity.csv`: supplier monthly total capacity and minimums.
- `supplier_product_terms.csv`: supplier-product unit cost, capacity,
  qualification, and eligibility.
- `demand.csv`: monthly channel-product demand.
- `initial_inventory.csv`: starting finished-goods inventory.
- `warehouse_capacity.csv`: monthly total inventory-space limit.
- `service_rules.csv`: channel-product backorder and fill-rate commitments.
- `fulfillment_windows.csv`: special same-month fulfillment commitments.

## Feasibility Rules

Submitted plans must respect workforce continuity, monthly hiring and firing
limits, plant labor capacities, plant-product qualification and setup rules,
supplier activation and product eligibility, product outsourcing share limits,
finished-goods inventory balance, warehouse space, terminal inventory targets,
channel-product backorder balance, monthly backorder caps, horizon fill-rate
commitments, special fulfillment windows, and zero ending backorders.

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

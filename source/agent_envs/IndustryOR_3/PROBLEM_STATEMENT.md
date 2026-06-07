# Problem Statement

## Industrial Context

A manufacturer of foldable tables is planning production, outsourcing, and
workforce actions for calendar year 2026. The original business question was a
six-month single-product foldable-table plan with initial workforce, initial
inventory, in-house production, outsourcing, inventory holding, backorders,
hiring, firing, regular labor, and overtime. This environment expands that
structure into a realistic multi-SKU sales-and-operations planning instance.

The company sells five table SKUs:

- `TBL_STD`: standard banquet folding table.
- `TBL_COMPACT`: compact apartment folding table.
- `TBL_TRAINING`: training-room flip-top table.
- `TBL_OUTDOOR`: weather-resistant outdoor folding table.
- `TBL_PREMIUM`: premium conference folding table.

Demand is forecast monthly by sales channel. The planning team must decide:

- end-of-month workforce, hires, and fires at each plant,
- regular-time and overtime production by plant and product,
- plant-product campaign setup decisions,
- whether to activate each outsourcing supplier by month,
- outsourced units by supplier and product,
- sales fulfilled by channel and product,
- end-of-month backorders by channel and product,
- end-of-month inventory by product.

The objective is to maximize total net profit over the 12-month horizon.

## Objective Definition

Maximize:

```text
sales revenue
- regular wage cost for all active workers
- overtime wage cost for overtime production labor hours
- in-house raw material cost
- hiring cost
- firing cost
- plant fixed monthly overhead
- plant-product setup cost
- outsourcing unit cost
- supplier fixed activation cost
- inventory holding cost
- backorder carrying cost
```

Regular wages are paid for every active worker for 160 hours per month,
regardless of utilization. Overtime wages are paid only for labor hours used by
overtime production. Sales revenue is earned when demand or prior backorders are
fulfilled, not when the product is merely produced.

## Data Dictionary

`data/config.json`

- `regular_hours_per_worker_month`: regular paid hours per worker per month.
- `max_overtime_hours_per_worker_month`: maximum overtime hours per active
  worker per month.
- `regular_wage_per_hour`, `overtime_wage_per_hour`: labor wage rates.
- `solver_mip_gap`: required SCIP MIP gap.
- `solution_columns`: exact required solution schema.

`data/months.csv`

- `month`: planning period label.
- `period_index`: chronological order.
- `quarter`: fiscal quarter.
- `season_label`: business season descriptor.

`data/products.csv`

- `product_id`: table SKU.
- `sales_price`: base unit revenue before channel multiplier.
- `raw_material_cost`: in-house material cost before plant multiplier.
- `labor_hours_per_unit`: direct labor hours before plant productivity
  multiplier.
- `inventory_holding_cost`: monthly cost per unit of ending inventory.
- `backorder_cost`: monthly cost per unit of ending backorder before channel
  multiplier.
- `warehouse_space_units`: warehouse space consumed by one unit.
- `terminal_min_inventory`: minimum required ending inventory after December.
- `max_horizon_outsource_share`: maximum outsourced units divided by total
  fulfilled sales for the product.

`data/channels.csv`

- `channel_id`: sales channel.
- `price_multiplier`: multiplier on product base price.
- `backorder_penalty_multiplier`: multiplier on product backorder cost.

`data/plants.csv`

- `plant_id`: production site.
- `initial_workforce`: active workers before January hiring/firing decisions.
- `min_workforce`, `max_workforce`: bounds on end-of-month workforce.
- `max_hires_per_month`, `max_fires_per_month`: monthly workforce action caps.
- `hire_cost`, `fire_cost`: cost per worker hired or fired.
- `regular_efficiency`, `overtime_efficiency`: plant-level labor productivity
  factors.
- `raw_material_cost_multiplier`: plant-specific material cost adjustment.
- `fixed_monthly_overhead`: fixed plant operating overhead incurred each month.

`data/plant_product_parameters.csv`

- `plant_id`, `product_id`: plant-product capability key.
- `qualified_from_month`: first month production is allowed.
- `min_batch_units_if_produced`: minimum production if setup is active.
- `max_monthly_units`: campaign production cap before availability factor.
- `setup_cost_per_month`: fixed cost when setup is active.
- `productivity_multiplier`: product-specific plant productivity factor.

`data/plant_month_availability.csv`

- `regular_capacity_factor`: monthly multiplier on regular labor capacity.
- `overtime_capacity_factor`: monthly multiplier on overtime labor capacity.
- `availability_note`: business explanation.

`data/outsourcing_suppliers.csv`

- `supplier_id`: external finished-goods supplier.
- `fixed_monthly_cost_if_used`: fixed cost if the supplier is activated.
- `description`: supplier business role.

`data/supplier_month_capacity.csv`

- `month`, `supplier_id`: supplier month key.
- `total_monthly_capacity`: total outsourced units available across products.
- `min_monthly_units_if_used`: minimum total outsourced units if activated.

`data/supplier_product_terms.csv`

- `supplier_id`, `product_id`: supplier-product key.
- `unit_cost`: all-inclusive outsourced finished-goods cost.
- `monthly_product_capacity`: product cap if the supplier is active.
- `qualified_from_month`: first month the supplier may provide the product.
- `allowed`: `1` if the product may be outsourced to the supplier, otherwise
  `0`.

`data/demand.csv`

- `month`, `channel_id`, `product_id`: demand key.
- `demand_units`: forecast demand in units.

`data/initial_inventory.csv`

- `product_id`: SKU.
- `initial_inventory_units`: finished-goods inventory at the start of January.

`data/warehouse_capacity.csv`

- `month`: planning period.
- `space_capacity_units`: maximum end-of-month inventory space across products.

`data/service_rules.csv`

- `channel_id`, `product_id`: service-rule key.
- `max_monthly_backorder_fraction`: maximum end-of-month backorder divided by
  that month's demand.
- `min_horizon_fill_rate`: minimum fulfilled sales divided by total demand over
  the full horizon.

`data/fulfillment_windows.csv`

- `month`, `channel_id`, `product_id`: special contract key.
- `min_sales_fraction_of_current_demand`: minimum in-month sales as a fraction
  of the same month's demand.
- `rule_note`: business explanation.

## Feasibility Rules

### Workforce Balance

For every plant and month:

```text
workforce[t,p] = workforce[t-1,p] + hire[t,p] - fire[t,p]
```

January uses `initial_workforce` as the previous workforce. Workforce, hiring,
and firing are integer worker counts. End-of-month workforce must lie between
`min_workforce` and `max_workforce`. Monthly hires and fires must not exceed
their plant caps.

### Labor Capacity

For every plant and month, regular production labor hours must not exceed:

```text
workforce[t,p] * regular_hours_per_worker_month
* regular_efficiency[p] * regular_capacity_factor[t,p]
```

Overtime production labor hours must not exceed:

```text
workforce[t,p] * max_overtime_hours_per_worker_month
* overtime_efficiency[p] * overtime_capacity_factor[t,p]
```

Labor hours for plant-product production equal:

```text
labor_hours_per_unit[product] / productivity_multiplier[plant,product]
* produced_units
```

### Plant-Product Campaigns

Production is allowed only for plant-product rows listed in
`plant_product_parameters.csv`. For every listed plant-product-month:

- production is zero before `qualified_from_month`,
- positive production requires `setup = 1`,
- if `setup = 1`, production must be at least
  `min_batch_units_if_produced`,
- production must not exceed `max_monthly_units` multiplied by the plant-month
  regular availability factor,
- setup cost is incurred when `setup = 1`.

### Outsourcing

For every supplier and month:

- total outsourced units from that supplier must be zero unless
  `supplier_use = 1`,
- if `supplier_use = 1`, total outsourced units must be at least
  `min_monthly_units_if_used`,
- total outsourced units must not exceed `total_monthly_capacity`,
- fixed supplier cost is incurred when `supplier_use = 1`.

For every supplier-product-month:

- outsourcing is allowed only if `allowed = 1`,
- outsourcing is zero before `qualified_from_month`,
- outsourcing must not exceed `monthly_product_capacity` if the supplier is
  active.

For every product, total outsourced units over the horizon must not exceed
`max_horizon_outsource_share` times total fulfilled sales of that product.

### Inventory Balance

For every product and month:

```text
inventory[t,g] =
inventory[t-1,g]
+ sum_p regular_production[t,p,g]
+ sum_p overtime_production[t,p,g]
+ sum_s outsourcing[t,s,g]
- sum_c sales[t,c,g]
```

January uses `initial_inventory_units` as previous inventory.

Warehouse space must satisfy:

```text
sum_g warehouse_space_units[g] * inventory[t,g]
<= space_capacity_units[t]
```

December ending inventory must be at least `terminal_min_inventory` for every
product.

### Backorder Balance And Service

For every channel, product, and month:

```text
backorder[t,c,g] =
backorder[t-1,c,g] + demand[t,c,g] - sales[t,c,g]
```

Initial backorders are zero. Ending December backorders must be zero for every
channel-product pair.

Monthly backorders must not exceed:

```text
max_monthly_backorder_fraction[c,g] * demand[t,c,g]
```

Horizon fulfilled sales must satisfy:

```text
sum_t sales[t,c,g] >= min_horizon_fill_rate[c,g] * sum_t demand[t,c,g]
```

For rows in `fulfillment_windows.csv`, same-month sales must satisfy:

```text
sales[t,c,g] >= min_sales_fraction_of_current_demand[t,c,g] * demand[t,c,g]
```

## Submission Schema

Submit `submissions/solution.csv` with exactly these columns:

```csv
variable,month,product,plant,supplier,channel,quantity
```

Allowed variables are:

- `workforce`, `hire`, `fire`
- `regular_production`, `overtime_production`, `setup`
- `supplier_use`, `outsourcing`
- `sales`, `backorder`, `inventory`

Use blank fields where a dimension does not apply.

Additional real operating rules are published in `promotion_commitments.csv`, `warehouse_zone_capacity.csv`, and `family_changeover_budget.csv`. Promotion windows require direct sales in the campaign month, warehouse zones cap selected product-family inventory, and plant-month tooling budgets limit simultaneous active campaigns within a family.

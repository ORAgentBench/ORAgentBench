# Problem Statement

## Industrial Context

Red Star Plastics Factory produces molded plastic containers for retail,
food-service, medical, and industrial customers. The original seed problem asks
how to produce six container sizes when each produced size incurs a fixed setup
cost and larger containers may substitute for smaller-container demand. This
environment keeps that mathematical core and expands it into a realistic
multi-month production and fulfillment planning problem.

The company now plans nine months of operations for nine SKUs:

- the original seed sizes: 1500, 2500, 4000, 6000, 9000, and 12000 cubic cm,
- expanded logistics sizes: 18000, 24000, and 32000 cubic cm.

The planning team decides:

- regular-time production by month, plant, and product,
- overtime production by month, plant, and product,
- monthly product setup decisions,
- channel demand fulfillment by demand product and supplied product,
- end-of-month inventory by product.

All demand must be fulfilled in the month it occurs. A supplied product can
satisfy a demand product only if the substitution table allows it. The allowed
substitution structure preserves the seed rule: same-size or larger-volume
containers may be used, while smaller containers may not fulfill larger demand.

## Objective Definition

Minimize:

```text
in-house regular and overtime production variable cost
+ overtime labor premium
+ fixed product setup activation cost
+ end-of-month inventory holding cost
+ substitution oversizing and relabeling cost
```

Production cost uses the product base variable cost and the plant-product
variable cost multiplier. Overtime also incurs an extra labor-hour premium from
`data/config.json`. Setup cost is charged once for each product-month setup
binary equal to `1`.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `binary_tolerance`: evaluator tolerances.
- `overtime_premium_per_labor_hour`: extra cost for overtime production labor.
- `solution_columns`: exact required solution schema.

`data/months.csv`

- `month`: planning period label.
- `period_index`: chronological order.
- `quarter`: fiscal quarter.
- `season_factor`, `season_note`: demand generation context.

`data/products.csv`

- `product_id`: container SKU.
- `seed_code`: original seed code for the six seed SKUs, or `expanded`.
- `volume_cm3`: physical container volume.
- `resin_family`: resin family consumed by production.
- `base_variable_cost`: base in-house production cost per unit.
- `labor_hours_per_unit`: direct labor hours before plant-product efficiency.
- `resin_kg_per_unit`: resin consumed per produced unit.
- `holding_cost_per_unit_month`: monthly inventory holding cost.
- `warehouse_space_units`: warehouse space per ending-inventory unit.
- `terminal_min_inventory_units`: minimum ending inventory after September.

`data/product_setup_rules.csv`

- `product_id`: SKU key.
- `fixed_activation_cost`: cost if the product setup is active in a month.
- `min_total_units_if_activated`: minimum total production of the product over
  all plants if setup is active.

`data/plants.csv`

- `plant_id`: production site.
- `plant_name`: descriptive site name.
- `business_note`: plant role.

`data/plant_product_parameters.csv`

- `plant_id`, `product_id`: plant-product capability key.
- `qualified_from_month`: first month the plant may produce the product.
- `max_monthly_units`: maximum monthly production for the plant-product pair.
- `variable_cost_multiplier`: plant-product cost adjustment.
- `labor_efficiency_multiplier`: divisor on product labor hours.

`data/plant_month_availability.csv`

- `regular_labor_hours`: regular labor-hour capacity.
- `overtime_labor_hours`: overtime labor-hour capacity.
- `availability_note`: operational context.

`data/resin_capacity.csv`

- `month`, `plant_id`, `resin_family`: resin capacity key.
- `resin_kg_capacity`: maximum resin kilograms available.

`data/channels.csv`

- `channel_id`: sales channel.
- `channel_name`: business name.
- `priority_rank`, `business_note`: context only.

`data/demand.csv`

- `month`, `channel_id`, `product_id`: demand key.
- `demand_units`: required units to fulfill in that month.

`data/substitution_rules.csv`

- `demand_product_id`: requested SKU.
- `supply_product_id`: SKU actually supplied.
- `allowed`: `1` if the substitution arc is allowed.
- `volume_slack_cm3`: supplied volume minus demanded volume when positive.
- `unit_substitution_cost`: per-unit cost for using the arc.

`data/service_rules.csv`

- `channel_id`, `product_id`: service key.
- `min_direct_fraction`: minimum share of demand fulfilled by the exact SKU.
- `max_substitution_fraction`: maximum share fulfilled by larger substitutes.

`data/initial_inventory.csv`

- `product_id`: SKU key.
- `initial_inventory_units`: inventory available before January.

`data/warehouse_capacity.csv`

- `month`: planning period.
- `space_capacity_units`: maximum end-of-month inventory space.

`data/contract_commitments.csv`

- `contract_id`: contract key.
- `start_month`, `end_month`: inclusive contract window.
- `channel_id`, `product_id`: exact SKU commitment key.
- `min_exact_fulfillment_units`: minimum direct fulfillment over the window.
- `contract_note`: business explanation.

## Feasibility Rules

### Setup And Production

For each month and product, `setup[t,g]` is binary. Production of product `g`
at any plant in month `t` is zero unless `setup[t,g] = 1`.

If `setup[t,g] = 1`, total production of product `g` across all plants must be
at least `min_total_units_if_activated[g]`.

For every plant-product-month:

- production is allowed only if the pair appears in
  `plant_product_parameters.csv`,
- production is zero before `qualified_from_month`,
- production must not exceed `max_monthly_units`.

### Labor And Resin Capacity

Regular production labor hours at each plant and month must not exceed
`regular_labor_hours`. Overtime production labor hours must not exceed
`overtime_labor_hours`.

Labor hours for plant-product production equal:

```text
labor_hours_per_unit[product] / labor_efficiency_multiplier[plant,product]
* produced_units
```

For each plant, month, and resin family:

```text
sum(resin_kg_per_unit[product] * production[t,plant,product])
<= resin_kg_capacity[t,plant,resin_family]
```

### Demand Fulfillment And Substitution

For every month, channel, and demand product:

```text
sum over allowed supply products fulfillment[t,channel,demand_product,supply_product]
= demand_units[t,channel,demand_product]
```

Only rows with `allowed = 1` in `substitution_rules.csv` may be used. Same-SKU
fulfillment is direct fulfillment. Larger-SKU fulfillment is substitution.

For every channel-product-month:

```text
direct fulfillment >= min_direct_fraction * demand
substituted fulfillment <= max_substitution_fraction * demand
```

### Inventory And Warehouse

For every product and month:

```text
inventory[t,product]
= previous_inventory[product]
+ sum_p regular_production[t,p,product]
+ sum_p overtime_production[t,p,product]
- sum over channels and demand products fulfillment[t,channel,demand_product,product]
```

January uses `initial_inventory_units` as the previous inventory. Ending
September inventory must meet `terminal_min_inventory_units`.

For each month:

```text
sum_product warehouse_space_units[product] * inventory[t,product]
<= space_capacity_units[t]
```

### Contract Commitments

For every row in `contract_commitments.csv`, exact fulfillment of that product
for that channel over the inclusive month window must be at least
`min_exact_fulfillment_units`.

## Required Solution Schema

Submit `submissions/solution.csv` with exactly these columns:

```csv
variable,month,plant,product,channel,demand_product,supply_product,quantity
```

Use:

- `regular_production`: month, plant, product.
- `overtime_production`: month, plant, product.
- `setup`: month, product.
- `fulfillment`: month, channel, demand_product, supply_product.
- `inventory`: month, product.

Leave non-applicable fields blank.

Additional manufacturing realism is published in `mold_family_capacity.csv`, `resin_purge_rules.csv`, and `hygiene_campaign_windows.csv`. Mold families limit simultaneous active products and total units, resin-purge rules limit active resin families at selected plants/months, and hygiene windows require audited plant supply for medical, food-service, or industrial commitments.

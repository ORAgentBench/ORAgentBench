# Problem Statement

## Industrial Context

A contract manufacturer produces industrial drive assemblies for framework
orders. The original seed problem planned three products across four quarters:
known contract reservations, no starting inventory, a 150-unit ending inventory
target for each product, a quarterly production-hour limit, product I prohibited
in quarter 2 because of equipment changes, and a cost tradeoff between holding
inventory and delaying deliveries.

This environment expands that seed into an eight-quarter contract assembly
planning problem. The company now makes six assembly products:

- `PROD_I`: standard modular drive assembly, seed product I.
- `PROD_II`: heavy-duty drive assembly, seed product II.
- `PROD_III`: precision servo assembly, seed product III.
- `PROD_IV`: compact retrofit assembly.
- `PROD_V`: sealed outdoor assembly.
- `PROD_VI`: export-certified assembly kit.

The planning team must decide:

- how much to produce on regular time and overtime in each production cell,
- which cell-product campaigns to set up,
- how much raw material to procure,
- which subcontractors to activate and how much finished product to buy,
- how much to ship to each customer segment,
- how much backlog and finished-goods inventory to carry at quarter end.

The objective is to minimize total cost over the horizon.

## Objective Definition

Minimize:

```text
in-house conversion cost
+ overtime premium
+ material procurement cost
+ cell fixed operating cost
+ cell-product setup cost
+ subcontracted finished-goods cost
+ subcontractor fixed activation cost
+ inventory holding cost
+ delivery-delay compensation
```

Delay compensation is charged on end-of-quarter backlog by customer and product.
Inventory holding cost is charged on end-of-quarter inventory by product.
Subcontracted products are finished goods and do not consume public material
supply.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `binary_tolerance`: evaluator tolerances.
- `solution_columns`: exact required solution schema.

`data/quarters.csv`

- `quarter`: planning period label.
- `period_index`: chronological order.
- `calendar_label`: display label.
- `season_note`: business note.

`data/products.csv`

- `product_id`: finished assembly product.
- `seed_product`: seed product mapping or `extension`.
- `family`: product family.
- `processing_hours_per_unit`: base production hours per unit.
- `conversion_cost_per_unit`: regular in-house conversion cost before cell
  multiplier.
- `holding_cost_per_unit_quarter`: inventory cost per unit at quarter end.
- `delay_penalty_per_unit_quarter`: base delivery-delay compensation per unit of
  quarter-end backlog.
- `terminal_min_inventory`: required ending inventory after the final quarter.
- `warehouse_space_units`: warehouse space consumed by one unit.
- `max_horizon_subcontract_share`: maximum subcontracted units divided by total
  shipped units for that product.

`data/customers.csv`

- `customer_id`: customer segment.
- `delay_penalty_multiplier`: multiplier on product backlog compensation.
- `max_quarterly_backlog_fraction`: default segment backlog cap.
- `min_horizon_fill_rate`: default segment full-horizon fill-rate target.

`data/demand.csv`

- `quarter`, `customer_id`, `product_id`: demand key.
- `demand_units`: contract reservations in units.

`data/production_cells.csv`

- `cell_id`: production cell.
- `regular_hours_per_quarter`: regular capacity.
- `overtime_hours_per_quarter`: overtime capacity.
- `hourly_overtime_premium`: cost per overtime production hour.
- `fixed_operating_cost_per_quarter`: fixed cost for the cell each quarter.

`data/cell_product_parameters.csv`

- `cell_id`, `product_id`: capability key.
- `qualified_from_quarter`: first quarter production is allowed.
- `min_batch_units_if_setup`: minimum production if setup is active.
- `max_units_per_quarter`: campaign cap before availability and overrides.
- `setup_cost_per_quarter`: fixed setup cost if the campaign is active.
- `labor_efficiency_multiplier`: productivity multiplier for labor hours.
- `conversion_cost_multiplier`: cell-specific multiplier on conversion cost.

`data/quarter_cell_availability.csv`

- `regular_capacity_factor`: multiplier on regular cell hours.
- `overtime_capacity_factor`: multiplier on overtime cell hours.
- `availability_note`: reason for derate or extra overtime.

`data/product_quarter_overrides.csv`

- `quarter`, `cell_id`, `product_id`: override key.
- `max_units_override`: special cap that replaces the normal campaign cap.
- `rule_note`: business explanation.

The row setting `PROD_I` cap to zero in every cell during `2026Q2` preserves the
seed rule that product I cannot be produced in the second quarter.

`data/materials.csv`

- `material_id`: raw material kit.
- `cost_per_unit`: procurement cost per material unit.

`data/material_bom.csv`

- `product_id`, `material_id`: bill-of-materials key.
- `units_material_per_unit_product`: material units consumed per in-house
  finished unit.

`data/material_supply.csv`

- `quarter`, `material_id`: supply key.
- `max_available_units`: quarterly procurement limit.

`data/subcontract_suppliers.csv`

- `supplier_id`: subcontractor.
- `fixed_cost_per_quarter_if_used`: fixed cost if activated.

`data/supplier_quarter_capacity.csv`

- `quarter`, `supplier_id`: supplier-quarter key.
- `total_capacity_units`: total finished units available across products.
- `min_units_if_used`: minimum total units if the supplier is activated.

`data/supplier_product_terms.csv`

- `supplier_id`, `product_id`: supplier-product key.
- `unit_cost`: all-inclusive finished-goods cost.
- `quarter_product_capacity`: product cap if supplier is active.
- `qualified_from_quarter`: first quarter the supplier may provide the product.
- `allowed`: `1` if allowed, otherwise `0`.

`data/initial_inventory.csv`

- `product_id`: finished product.
- `initial_inventory_units`: inventory at the beginning of `2026Q1`.

`data/warehouse_capacity.csv`

- `quarter`: planning period.
- `space_capacity_units`: maximum end-of-quarter inventory space across products.

`data/service_rules.csv`

- `customer_id`, `product_id`: service key.
- `max_quarterly_backlog_fraction`: maximum end-of-quarter backlog divided by
  same-quarter demand.
- `min_horizon_fill_rate`: minimum shipped units divided by total demand over
  the horizon.

`data/fulfillment_windows.csv`

- `quarter`, `customer_id`, `product_id`: special commitment key.
- `min_ship_fraction_of_current_demand`: minimum same-quarter shipment as a
  fraction of current-quarter demand.
- `rule_note`: business explanation.

## Feasibility Rules

### Production Campaigns

Production is allowed only for rows in `cell_product_parameters.csv`. For each
listed cell-product-quarter:

- no production is allowed before `qualified_from_quarter`,
- positive production requires `setup = 1`,
- if `setup = 1`, total regular plus overtime production must be at least
  `min_batch_units_if_setup`,
- total regular plus overtime production must not exceed the effective campaign
  cap,
- setup cost is incurred if `setup = 1`.

The normal effective campaign cap is:

```text
max_units_per_quarter * regular_capacity_factor
```

If `product_quarter_overrides.csv` has a row for that quarter, cell, and
product, use `max_units_override` instead. This can force production to zero.

### Cell Hour Capacity

For each quarter and cell, regular production hours must not exceed:

```text
regular_hours_per_quarter * regular_capacity_factor
```

Overtime production hours must not exceed:

```text
overtime_hours_per_quarter * overtime_capacity_factor
```

Production hours for a product-cell equal:

```text
processing_hours_per_unit / labor_efficiency_multiplier * produced_units
```

### Material Procurement

For each quarter and material, procurement must equal in-house bill-of-materials
consumption:

```text
procure_material[t,m] =
sum over cells and products of bom[g,m] * in_house_production[t,cell,g]
```

Procurement must not exceed `max_available_units`. Subcontracted finished goods
do not consume these materials.

### Subcontracting

For each supplier-quarter:

- subcontracting is zero unless `supplier_use = 1`,
- if `supplier_use = 1`, total subcontracted units must be at least
  `min_units_if_used`,
- total subcontracted units must not exceed `total_capacity_units`.

For each supplier-product-quarter:

- subcontracting is allowed only if `allowed = 1`,
- subcontracting is zero before `qualified_from_quarter`,
- subcontracting must not exceed `quarter_product_capacity` if the supplier is
  active.

For each product:

```text
sum subcontracted units <= max_horizon_subcontract_share * sum shipped units
```

### Inventory Balance

For each product and quarter:

```text
inventory[t,g] =
inventory[t-1,g]
+ sum_cell regular_production[t,cell,g]
+ sum_cell overtime_production[t,cell,g]
+ sum_supplier subcontract[t,supplier,g]
- sum_customer ship[t,customer,g]
```

Initial inventory comes from `initial_inventory.csv`.

Warehouse capacity:

```text
sum_g warehouse_space_units[g] * inventory[t,g] <= space_capacity_units[t]
```

Final-quarter inventory must be at least `terminal_min_inventory` for every
product.

### Backlog Balance And Service

For each customer, product, and quarter:

```text
backlog[t,c,g] = backlog[t-1,c,g] + demand[t,c,g] - ship[t,c,g]
```

Initial backlog is zero. Final-quarter backlog must be zero.

Quarterly backlog:

```text
backlog[t,c,g] <= max_quarterly_backlog_fraction[c,g] * demand[t,c,g]
```

Horizon fill rate:

```text
sum_t ship[t,c,g] >= min_horizon_fill_rate[c,g] * sum_t demand[t,c,g]
```

Rows in `fulfillment_windows.csv` impose:

```text
ship[t,c,g] >= min_ship_fraction_of_current_demand[t,c,g] * demand[t,c,g]
```

## Submission Schema

Submit `submissions/solution.csv` with exactly these columns:

```csv
variable,quarter,product,cell,supplier,customer,material,quantity
```

Allowed variables are:

- `regular_production`, `overtime_production`, `setup`
- `procure_material`
- `supplier_use`, `subcontract`
- `ship`, `backlog`, `inventory`

Use blank fields where a dimension does not apply.

Certification realism is published in `customer_certification_rules.csv`, `cell_certification_capacity.csv`, and `supplier_customer_eligibility.csv`. Some customer-product demand must be backed by certified in-house cells or qualified subcontractors, and audited certification capacity limits selected product families by quarter.

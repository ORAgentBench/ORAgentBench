# Problem Statement

## Industrial Context

Haus Toys is preparing its 2026 catalog. The source problem is the hard
`datasets/IndustryOR_fixedV2.jsonl` record with id `9`: choose production
quantities for toy trucks, airplanes, boats, and trains to maximize profit under
wood and steel limits, while enforcing truck/train exclusion, boat-implies-
airplane, and boat quantity no larger than train quantity.

This environment keeps that product-mix core but expands it into a realistic
multi-period planning task. Haus now chooses which toy SKUs to launch, which toy
families are active in the catalog, where to produce each SKU, whether to use
outsourcing suppliers, how to fulfill channel demand, and how much inventory or
backorder to carry over 12 months.

Demand for a product is binding only if that product is launched. If
`product_launch[p] = 1`, Haus commits to the forecast demand stream for that
product and must satisfy all balance, service, and terminal-backorder rules. If
`product_launch[p] = 0`, the product is not in the catalog: it may not be
produced, outsourced, sold, or carried as inventory.

## Objective Definition

Maximize total net profit:

```text
sales revenue
- in-house material cost
- in-house direct labor cost
- plant fixed monthly overhead
- plant-product setup cost
- product launch fixed cost
- outsourcing unit cost
- supplier fixed activation cost
- inventory holding cost
- backorder carrying cost
```

Sales revenue is earned when launched-product demand or prior backorders are
fulfilled. Material costs apply only to in-house production. Outsourced units are
finished goods and do not consume Haus wood or steel availability.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap, `0.0005`.
- `min_launched_products`: minimum number of SKU launches.
- `min_active_families`: minimum number of active catalog families.
- `solution_columns`: exact required solution schema.

`data/months.csv`

- `month`: planning period label.
- `period_index`: chronological order.
- `quarter`: fiscal quarter.
- `season_label`: business season descriptor.

`data/families.csv`

- `family_id`: seed product family.
- `seed_profit_per_unit`: profit coefficient from the original hard row.

`data/products.csv`

- `product_id`, `family_id`: SKU and seed family.
- `sales_price`: base unit revenue before channel multiplier.
- `direct_labor_hours`: direct labor hours before plant productivity multiplier.
- `inventory_holding_cost`: monthly cost per unit of ending inventory.
- `backorder_cost`: monthly cost per unit of ending backorder before channel
  multiplier.
- `warehouse_space_units`: warehouse space consumed by one unit.
- `launch_fixed_cost`: fixed catalog tooling and marketing cost if launched.
- `terminal_min_inventory`: minimum ending inventory if launched.
- `max_horizon_outsource_share`: maximum outsourced units divided by total
  fulfilled sales for the SKU.

`data/materials.csv`

- `material_id`: material resource.
- `unit_cost`: material cost per unit consumed by in-house production.

`data/product_materials.csv`

- `product_id`, `material_id`: product-material key.
- `units_per_inhouse_unit`: material units consumed per in-house produced unit.
  The wood and steel coefficients preserve the original seed ratios.

`data/material_availability.csv`

- `month`, `material_id`: monthly material budget key.
- `available_units`: maximum material units available for in-house production.
- `unit_cost`: material cost used in the objective for that month.

`data/family_policy.csv`

- `mutual_exclusion`: `lhs_family` and `rhs_family` cannot both be active.
- `implication`: if `lhs_family` is active, `rhs_family` must be active.
- `horizon_quantity_cap`: total launched-family supply from `lhs_family` cannot
  exceed `ratio` times total supply from `rhs_family`.

`data/plants.csv`

- `monthly_labor_hours`: base direct-labor hour capacity.
- `labor_cost_per_hour`: direct labor cost.
- `fixed_monthly_overhead`: fixed operating overhead incurred each month.
- `max_setup_campaigns`: maximum active plant-product setups in a month.

`data/plant_month_availability.csv`

- `labor_capacity_factor`: monthly multiplier on plant labor capacity.

`data/plant_product_parameters.csv`

- `plant_id`, `product_id`: plant-product capability key.
- `qualified_from_month`: first month production is allowed.
- `min_batch_units_if_produced`: minimum production if setup is active.
- `max_monthly_units`: campaign production cap before availability factor.
- `setup_cost_per_month`: fixed cost when setup is active.
- `productivity_multiplier`: plant-product labor productivity factor.

`data/product_resilience_rules.csv`

- `product_id`: launched product controlled by the resilience rule.
- `min_distinct_plants`: minimum number of distinct qualified in-house plants
  that must run at least one setup campaign for the launched product.
- `reason`: operational explanation.

`data/outsourcing_suppliers.csv`

- `supplier_id`: external finished-goods supplier.
- `fixed_monthly_cost_if_used`: fixed cost if supplier is activated.

`data/supplier_month_capacity.csv`

- `total_monthly_capacity`: total outsourced units available across products.
- `min_monthly_units_if_used`: minimum outsourced units if activated.

`data/supplier_product_terms.csv`

- `unit_cost`: all-inclusive outsourced finished-goods unit cost.
- `monthly_product_capacity`: product cap if the supplier is active.
- `qualified_from_month`: first month supplier may provide the product.
- `allowed`: `1` if the product may be outsourced to the supplier.

`data/channels.csv`

- `price_multiplier`: multiplier on product base price.
- `backorder_penalty_multiplier`: multiplier on product backorder cost.

`data/demand.csv`

- `demand_units`: forecast demand. This is multiplied by `product_launch[p]` in
  the demand/backorder balance.

`data/service_rules.csv`

- `max_monthly_backorder_fraction`: maximum end-of-month backorder divided by
  launched demand for that month.
- `min_horizon_fill_rate`: minimum fulfilled sales divided by launched demand
  over the full horizon.

`data/fulfillment_windows.csv`

- special in-month minimum-sales commitments for launched products.

`data/initial_inventory.csv`

- beginning finished-goods inventory. These synthetic SKUs start with zero
  inventory.

`data/warehouse_capacity.csv`

- monthly maximum end-of-month inventory space.

## Feasibility Rules

### Catalog Launches

Let `L[p]` be the binary product launch and `A[f]` the binary family-active
variable. For every product, `L[p] <= A[family[p]]`. For every family,
`A[f] <= sum L[p]` over products in that family. At least
`min_launched_products` SKUs and at least `min_active_families` families must be
chosen.

### Seed Family Policies

The policy table enforces the original hard-row logic:

- `TRUCK` and `TRAIN` cannot both be active.
- If `BOAT` is active, `AIRPLANE` must be active.
- Total `BOAT` supply over the horizon cannot exceed total `TRAIN` supply.

Supply for the quantity cap is in-house production plus outsourcing.

### Production, Setup, and Labor

Production is allowed only for listed plant-product rows. For each
plant-product-month:

- production is zero before `qualified_from_month`,
- positive production requires `plant_setup = 1`,
- `plant_setup <= product_launch`,
- if `plant_setup = 1`, production must be at least
  `min_batch_units_if_produced`,
- production must not exceed `max_monthly_units * labor_capacity_factor`,
- each plant can run at most `max_setup_campaigns` active campaigns per month.

Products listed in `product_resilience_rules.csv` must use at least the listed
number of distinct qualified in-house plants over the planning horizon if the
product is launched. This models launch tooling resilience and holiday surge
backup capacity.

Labor hours equal:

```text
direct_labor_hours[product] / productivity_multiplier[plant,product]
* production[month,plant,product]
```

and must not exceed the plant's monthly labor capacity after availability.

### Material Resources

For every month and material, in-house material consumption must not exceed
`available_units`. Wood and steel are the original seed resources, now expanded
into monthly budgets.

### Outsourcing

For every supplier-month, total outsourcing must be zero unless
`supplier_use = 1`. If active, it must be at least the supplier minimum and no
more than supplier total capacity. For every supplier-product-month,
outsourcing is allowed only if the term row exists, `allowed = 1`, the month is
not before qualification, and the product is launched. Product-level outsourcing
share cannot exceed `max_horizon_outsource_share * total_sales`.

### Demand, Sales, Backorders, and Inventory

For every month, channel, and product:

```text
backorder[t,c,p] = backorder[t-1,c,p]
                  + demand[t,c,p] * product_launch[p]
                  - sales[t,c,p]
```

Initial backorders are zero. Terminal backorders must be zero. Monthly
backorders and horizon fill-rate rules are applied to launch-scaled demand.
Special fulfillment windows require minimum in-month sales for launched
products.

For every month and product:

```text
inventory[t,p] = inventory[t-1,p]
               + sum production[t,*,p]
               + sum outsourcing[t,*,p]
               - sum sales[t,*,p]
```

Terminal inventory must meet `terminal_min_inventory * product_launch[p]`.
Warehouse capacity limits total inventory space each month.

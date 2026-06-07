# Problem Statement

## Industrial Context

Haus Toys is preparing its 2026 product catalog. The company must decide which
toy SKUs to launch, which product families will be active in the catalog, where
each launched SKU should be produced, whether external suppliers should be used,
how channel demand should be fulfilled, and how inventory and backorders should
be managed over a 12-month planning horizon.

The catalog decision drives the rest of the operating plan. If a product is
launched, Haus commits to serving the forecast demand stream for that product
and must manage production, outsourcing, inventory, backorders, service
requirements, and terminal conditions for it. If a product is not launched, it is
excluded from the catalog and cannot be produced, outsourced, sold, inventoried,
or used to satisfy demand.

The plan should maximize total net profit while respecting product-family
policies, production feasibility, material availability, supplier capacity,
service rules, warehouse limits, and launch-resilience requirements.

## Objective Definition

The objective is to maximize total net profit over the planning horizon.

Profit is driven by revenue from fulfilled sales, reduced by the operational and
strategic costs required to support the catalog. The model should account for:

- sales revenue from fulfilled demand and recovered backorders,
- material cost for in-house production,
- direct labor cost for in-house production,
- fixed monthly plant overhead,
- plant-product setup costs,
- fixed product launch costs,
- outsourced finished-goods purchase costs,
- supplier activation costs,
- inventory holding costs,
- backorder carrying costs.

Revenue is earned only when demand or prior backorders for launched products are
fulfilled. Producing a unit does not generate revenue until it is sold.

Material costs apply only to in-house production. Outsourced units are finished
goods and do not consume Haus's internal wood, steel, or other material
availability.

## Catalog and Family Decisions

Each SKU has a binary launch decision, and each product family has a binary
active-family decision.

A SKU may be launched only if its product family is active. A family may be
active only if at least one SKU in that family is launched. The catalog must
launch at least the required minimum number of SKUs and must activate at least
the required minimum number of product families.

If a product is not launched, all operating decisions associated with that
product must remain inactive. In particular, the product cannot have production,
outsourcing, sales, inventory, or backorders.

## Product-Family Policies

The product-family policy rules preserve the structure of the original toy
product-mix problem.

Some families are mutually exclusive and cannot both appear in the same catalog.
Some families have implication relationships, meaning that launching or
activating one family requires another family to be active as well.

The original seed logic is represented through three main policy types:

- the truck and train families cannot both be active,
- the boat family can be active only if the airplane family is also active,
- total boat-family supply over the horizon cannot exceed the allowed amount
  relative to train-family supply.

For the family-level quantity cap, supply includes both in-house production and
outsourced finished goods.

## Production, Setup, and Labor

In-house production is allowed only for plant-product combinations that are
listed as feasible in the plant-product parameter data. A plant cannot produce a
product before the month in which that plant-product combination becomes
qualified.

If a plant produces a product in a month, the corresponding plant-product setup
must be active. A setup may be active only for a launched product.

When a setup is active, production must satisfy the minimum batch requirement for
that plant-product combination. Production must also remain within the applicable
monthly campaign limit, after applying the plant's monthly labor availability
factor.

Each plant has a limit on how many product campaigns can be active in a month.
This limit reflects plant scheduling, tooling, and management capacity.

Labor use depends on the product's direct labor requirement and the productivity
of the plant-product combination. For each plant and month, total labor required
by all in-house production must remain within the plant's available labor
capacity after the monthly availability adjustment.

Some launched products are subject to resilience requirements. For these
products, Haus must use at least the specified number of distinct qualified
in-house plants over the planning horizon. This ensures that launched products
have sufficient backup capability and surge-capacity resilience.

## Material Resources

In-house production consumes materials according to each product's bill of
materials. The monthly consumption of each material must remain within the
available material budget for that month.

The wood and steel coefficients in the material data preserve the ratios from
the original seed product-mix problem, while extending them into a multi-month
planning setting.

Outsourced finished goods do not consume Haus's internal material resources.

## Outsourcing

Haus may use external suppliers to obtain finished goods, but outsourcing is
limited by supplier activation, product eligibility, qualification timing, and
capacity.

For each supplier and month, outsourced units may be purchased only if the
supplier is activated. If the supplier is not activated, no outsourced units may
be purchased from that supplier.

When a supplier is activated, the total outsourced quantity from that supplier
must satisfy the supplier's minimum monthly usage requirement and must not exceed
the supplier's total monthly capacity.

For each supplier-product-month combination, outsourcing is allowed only if the
supplier is approved for the product, the month is not before the supplier's
qualification month for that product, and the product itself has been launched.
Even when these conditions are satisfied, the outsourced quantity must stay
within the supplier-product monthly capacity.

Across the full planning horizon, each product's total outsourced quantity must
remain within its allowed maximum outsourcing share relative to total fulfilled
sales of that product.

## Demand, Sales, Backorders, and Inventory

Demand applies only to launched products. If a product is launched, Haus must
plan against its forecast demand stream across all months and channels. If a
product is not launched, its effective demand is ignored and no sales or
backorders may be reported for it.

For each month, channel, and product, ending backorders depend on the prior
month's backorders, current launched-product demand, and current sales. Initial
backorders are zero. By the end of the planning horizon, all backorders for
launched products must be cleared.

Monthly backorders must remain within the service limits for each
channel-product pair, measured against launch-scaled demand. Over the full
horizon, fulfilled sales must also meet the required minimum fill-rate target
for each applicable channel-product pair.

Some products and channels have special fulfillment-window commitments. These
commitments require a minimum amount of current-month launched demand to be
served in that same month, rather than relying only on later backorder recovery.

Inventory is tracked by month and product. Ending inventory increases through
in-house production and outsourced supply, and decreases through sales. Products
that are not launched cannot carry inventory. For launched products, ending
inventory after the final month must meet the required terminal minimum.

Warehouse space is limited each month. Total ending inventory, weighted by each
product's warehouse space requirement, must remain within the available monthly
warehouse capacity.

## Data Dictionary

`data/config.json`

- Solver settings, minimum catalog launch requirements, minimum active-family
  requirements, and the required solution schema.

`data/months.csv`

- Planning months, chronological order, fiscal quarter, and seasonal context.

`data/families.csv`

- Product-family identifiers and seed profit information from the original
  product-mix problem.

`data/products.csv`

- SKU identifiers, family membership, sales prices, labor requirements,
  inventory and backorder costs, warehouse space requirements, launch fixed
  costs, terminal inventory requirements, and outsourcing-share limits.

`data/materials.csv`

- Material resources and unit material costs.

`data/product_materials.csv`

- Product-material usage rates for in-house production.

`data/material_availability.csv`

- Monthly material availability and material costs used in the objective.

`data/family_policy.csv`

- Product-family policy rules, including mutual exclusions, implications, and
  horizon-level quantity caps between families.

`data/plants.csv`

- Plant labor capacity, labor cost, fixed overhead, and campaign-count limits.

`data/plant_month_availability.csv`

- Monthly plant labor availability factors.

`data/plant_product_parameters.csv`

- Feasible plant-product production combinations, qualification months, minimum
  batch sizes, monthly production caps, setup costs, and productivity
  multipliers.

`data/product_resilience_rules.csv`

- Requirements for launched products to be supported by a minimum number of
  distinct qualified in-house plants.

`data/outsourcing_suppliers.csv`

- External suppliers and fixed monthly activation costs.

`data/supplier_month_capacity.csv`

- Supplier monthly total capacity and minimum usage requirements.

`data/supplier_product_terms.csv`

- Supplier-product eligibility, unit outsourcing costs, product-specific
  capacities, qualification months, and allowed-status flags.

`data/channels.csv`

- Sales channels, price multipliers, and backorder penalty multipliers.

`data/demand.csv`

- Monthly channel-product demand forecasts. Demand is binding only for launched
  products.

`data/service_rules.csv`

- Monthly backorder limits and full-horizon fill-rate requirements.

`data/fulfillment_windows.csv`

- Special in-month minimum-sales commitments for launched products.

`data/initial_inventory.csv`

- Beginning finished-goods inventory. The synthetic SKUs start with zero
  inventory.

`data/warehouse_capacity.csv`

- Monthly warehouse capacity for finished-goods inventory.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,product,plant,supplier,channel,family,quantity
family_active,,,,,,AIRPLANE,1
product_launch,,PLANE_GLIDER,,,,,1
plant_setup,2026-01,PLANE_GLIDER,P_WOODSHOP,,,,1
supplier_use,2026-03,,,S_IMPORT,,,1
production,2026-01,PLANE_GLIDER,P_WOODSHOP,,,,1200
outsourcing,2026-03,PLANE_GLIDER,,S_IMPORT,,,400
sales,2026-01,PLANE_GLIDER,,,C_ECOMM,,300
backorder,2026-01,PLANE_GLIDER,,,C_ECOMM,,0
inventory,2026-01,PLANE_GLIDER,,,,,900
```

Rows with zero quantities are allowed. The evaluator ignores tiny numerical
noise. `family_active`, `product_launch`, `plant_setup`, and `supplier_use` rows
are binary and must be reported as `0` or `1` in the `quantity` column.
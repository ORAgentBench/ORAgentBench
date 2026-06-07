# Haus Toys Catalog Launch And Production Plan

Haus Toys must choose which toy families and SKUs to launch, then plan monthly
production, outsourcing, sales, backorders, and inventory across the listed
months. The catalog includes toy trucks, airplanes, boats, and trains, sold
through multiple channels and supported by internal plants and outside
suppliers.

Build a feasible, high-profit plan from the public data files. Net profit is
sales revenue minus material, labor, plant overhead, setup, launch,
outsourcing, supplier activation, inventory holding, and backorder cost.

## Planning Rules

The planning horizon is the ordered set of months in `data/months.csv`.
Products belong to families. A product can be launched only if its family is
active, and an active family must have at least one launched product. The plan
must launch at least the configured number of products and activate at least
the configured number of families.

Family portfolio rules in `data/family_policy.csv` must be respected. These
rules can require two families not to be active together, require one active
family to imply another, or cap one family's total horizon supply relative to
another family's supply. Total family supply counts both internal production
and outsourcing.

Only launched products create demand, initial inventory, production setups,
outsourcing, sales, backorders, and terminal inventory obligations. A product
that is not launched should have no material activity.

Internal production is performed at listed plants. A plant can make a product
only when the plant-product capability is listed and qualified for the month.
Opening production for a plant-product-month requires a setup decision. If a
setup is open, production must meet the listed minimum batch and may not exceed
the monthly capability after applying the plant-month labor availability
factor. Each plant also has a limit on the number of setup campaigns in a
month.

Plant labor use depends on product direct labor hours and the plant-product
productivity multiplier. Total labor use at each plant and month must fit
within the available plant labor capacity. Internal production also consumes
materials according to `data/product_materials.csv`, and monthly material use
must not exceed `data/material_availability.csv`.

Outsourcing is controlled by supplier activation. A supplier used in a month
has a fixed activation cost, total monthly capacity, and a minimum monthly
volume commitment. Product-specific supplier terms determine which products a
supplier may build, when that qualification begins, unit cost, and
month-product capacity. Outsourcing for a product is allowed only when that
product is launched. Over the full horizon, each product's outsourced quantity
is capped as a share of that product's total sales.

Sales are tracked by month, channel, and product. Channel price multipliers
modify product sales prices. Unmet launched demand becomes backorder for the
same channel and product and carries forward until sold later. Monthly
backorder may not exceed the channel-product fraction in
`data/service_rules.csv`, horizon sales must meet the required fill rate, and
final backorder must be zero. Rows in `data/fulfillment_windows.csv` impose
additional minimum same-month sales fractions for selected demand.

Finished inventory carries forward by product. Monthly inventory must reconcile
prior inventory, internal production, outsourcing, and sales. Inventory uses
warehouse space and must fit within each month's warehouse capacity. At the end
of the horizon, every launched product must meet its terminal inventory target.

All submitted quantities must be nonnegative. `family_active`,
`product_launch`, `plant_setup`, and `supplier_use` rows must be binary values.

## Data Files

- `data/config.json`: environment metadata, objective direction, tolerances,
  launch and family minimums, solver gap target, and required solution columns.
- `data/months.csv`: ordered planning months and seasonal labels.
- `data/families.csv`: product-family definitions and seed context.
- `data/family_policy.csv`: family activation and relative supply policies.
- `data/products.csv`: product family, description, price, labor, holding and
  backorder costs, warehouse space, launch fixed cost, terminal inventory, and
  outsourcing-share cap.
- `data/channels.csv`: sales channel descriptions, price multipliers, and
  backorder penalty multipliers.
- `data/demand.csv`: demand by month, channel, and product.
- `data/plants.csv`: plant labor capacity, labor cost, fixed overhead, and
  setup campaign limits.
- `data/plant_month_availability.csv`: monthly labor availability factors by
  plant.
- `data/plant_product_parameters.csv`: plant-product qualifications, minimum
  batch sizes, production caps, setup costs, and productivity multipliers.
- `data/materials.csv`: material descriptions.
- `data/product_materials.csv`: material requirements per internally produced
  unit.
- `data/material_availability.csv`: monthly material availability and material
  unit cost.
- `data/outsourcing_suppliers.csv`: supplier descriptions and fixed monthly
  activation costs.
- `data/supplier_month_capacity.csv`: supplier monthly capacity and minimum
  usage commitments.
- `data/supplier_product_terms.csv`: supplier-product eligibility,
  qualification timing, unit cost, and product capacity.
- `data/initial_inventory.csv`: beginning inventory by product.
- `data/warehouse_capacity.csv`: warehouse space capacity by month.
- `data/service_rules.csv`: monthly backorder limits and horizon fill-rate
  commitments by channel and product.
- `data/fulfillment_windows.csv`: optional same-month fulfillment commitments.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, profit or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
variable,month,product,plant,supplier,channel,family,quantity
```

Allowed `variable` values are:

- `family_active`: binary indicator that a family is active. Fill `family`.
- `product_launch`: binary indicator that a product is launched. Fill
  `product`.
- `plant_setup`: binary setup indicator for a plant-product-month campaign.
  Fill `month`, `product`, and `plant`.
- `supplier_use`: binary indicator that a supplier is active in a month. Fill
  `month` and `supplier`.
- `production`: internal production for a plant, product, and month. Fill
  `month`, `product`, and `plant`.
- `outsourcing`: outsourced units from a supplier for a product in a month.
  Fill `month`, `product`, and `supplier`.
- `sales`: units sold to a channel for a product in a month. Fill `month`,
  `product`, and `channel`.
- `backorder`: ending backorder for a channel and product in a month. Fill
  `month`, `product`, and `channel`.
- `inventory`: ending inventory for a product in a month. Fill `month` and
  `product`.

Leave dimensions blank when they are not listed for that variable. Quantities
must be nonnegative numeric values. Omit zero rows or include them with
quantity `0`; each variable-dimension combination should appear at most once.

# Red Star Container Substitution And Molding Plan

Red Star Plastics must plan monthly molding, fulfillment, and inventory for a
portfolio of food-service, retail, and medical packaging containers. Demand is
listed by month, channel, and requested product. The company may satisfy some
requests with larger allowed container substitutes, but exact-size service
requirements and contract commitments still matter.

Build a feasible, low-cost plan from the public data files. Total cost includes
regular and overtime production cost, product setup cost, inventory holding
cost, and substitution handling cost.

## Planning Rules

The planning horizon is the ordered set of months in `data/months.csv`.
Inventory carries forward from one month to the next.

Production is split into regular and overtime quantities by month, plant, and
product. A plant can produce a product only when that plant-product capability
is listed and the product is qualified for the month. Production at each plant
uses labor according to the product labor requirement and the plant-product
efficiency multiplier, and must fit within that plant's regular and overtime
labor availability for the month.

Each product has a monthly setup indicator. Total production of a product in a
month may occur only when the setup is active, must respect every
plant-product monthly campaign cap, and must meet the product-level minimum
monthly batch when the setup is active. Setups carry the fixed activation cost
listed in `data/product_setup_rules.csv`.

Products belong to resin families and consume resin per produced unit. For each
month, plant, and resin family, production must stay within the listed resin
capacity.

Fulfillment is reported by month, channel, requested product, and supplied
product. Every monthly channel-product demand quantity must be fully satisfied.
Only substitutions marked as allowed in `data/substitution_rules.csv` may be
used. Direct fulfillment uses the same requested and supplied product; other
allowed fulfillment rows represent substitution and carry the listed per-unit
substitution cost.

Service rules limit how much demand may be substituted and require a minimum
direct-fill fraction for every channel and requested product. Contract rows add
minimum exact-fulfillment commitments over their listed month ranges.

Ending inventory is tracked by product. Inventory must reconcile prior
inventory, regular production, overtime production, and all uses of that product
as exact or substitute supply. Inventory consumes warehouse space and must fit
within each month's warehouse capacity. At the end of the horizon, every product
must meet its terminal inventory target.

All submitted quantities must be nonnegative. `setup` rows must be binary
values.

## Data Files

- `data/config.json`: environment metadata, objective direction, tolerances,
  overtime premium, solver gap target, and required solution columns.
- `data/months.csv`: ordered planning months and seasonal context.
- `data/products.csv`: product descriptions, resin family, base production
  cost, labor and resin requirements, holding cost, warehouse space, and
  terminal inventory target.
- `data/plants.csv`: plant identifiers and business notes.
- `data/plant_product_parameters.csv`: plant-product qualifications, monthly
  production caps, cost multipliers, and labor efficiency multipliers.
- `data/plant_month_availability.csv`: regular and overtime labor availability
  by month and plant.
- `data/product_setup_rules.csv`: product setup fixed costs and minimum
  monthly batch sizes.
- `data/resin_capacity.csv`: resin-family capacity by month and plant.
- `data/channels.csv`: demand channel identifiers, priorities, and notes.
- `data/demand.csv`: demand by month, channel, and requested product.
- `data/substitution_rules.csv`: allowed requested-product to supplied-product
  substitutions, volume slack, and substitution costs.
- `data/service_rules.csv`: minimum direct-fill fractions and maximum
  substitution fractions by channel and requested product.
- `data/contract_commitments.csv`: exact-fulfillment commitments over specified
  month ranges.
- `data/initial_inventory.csv`: beginning inventory by product.
- `data/warehouse_capacity.csv`: warehouse space capacity by month.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, objective or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
variable,month,plant,product,channel,demand_product,supply_product,quantity
```

Allowed `variable` values are:

- `regular_production`: regular-time production. Fill `month`, `plant`, and
  `product`.
- `overtime_production`: overtime production. Fill `month`, `plant`, and
  `product`.
- `setup`: binary monthly setup indicator for a product. Fill `month` and
  `product`.
- `fulfillment`: demand fulfillment. Fill `month`, `channel`,
  `demand_product`, and `supply_product`.
- `inventory`: ending inventory for a product. Fill `month` and `product`.

Leave dimensions blank when they are not listed for that variable. Quantities
must be nonnegative numeric values. Omit zero rows or include them with
quantity `0`; the evaluator aggregates rows by their valid dimensions.

# Red Star One-Month Container Substitution Plan

Red Star Plastics must plan one month of production, demand fulfillment, and
ending inventory for a small set of food-container sizes. Customer demand is
listed by channel and requested container size. A demand request may be filled
with the exact requested product or with a larger allowed substitute when the
substitution table permits it.

Build a feasible, low-cost plan from the public data files. Total cost includes
container production cost and any substitution handling cost.

## Planning Rules

Production is reported by product. Total production across all products must
fit within the monthly production capacity, and each product has its own maximum
production quantity.

Fulfillment is reported by channel, requested product, and supplied product.
Every channel-product demand quantity must be fully satisfied by allowed
fulfillment rows. Exact fulfillment has no substitution penalty; larger
substitutes may carry the per-unit handling cost listed in the substitution
table. Unlisted or disallowed substitutions may not be used.

Inventory is tracked by supplied product. Ending inventory must reconcile
beginning inventory, production, and all uses of that product to fulfill exact
or substitute demand. Ending inventory for every product must meet the terminal
minimum inventory target.

## Data Files

- `data/config.json`: environment name, total production capacity,
  feasibility tolerance, objective direction, and required solution columns.
- `data/products.csv`: product-level production cost, beginning inventory,
  maximum production quantity, and terminal inventory target.
- `data/channels.csv`: demand channel identifiers.
- `data/demand.csv`: demand by channel and requested product.
- `data/substitution_rules.csv`: allowed requested-product to supplied-product
  substitutions and their per-unit substitution costs.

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
variable,channel,demand_product,supply_product,quantity
```

Allowed `variable` values are:

- `production`: produced units of a product. Fill `demand_product` with the
  product ID; leave `channel` and `supply_product` blank.
- `fulfillment`: units of a channel's requested product filled by a supplied
  product. Fill `channel`, `demand_product`, and `supply_product`.
- `inventory`: ending inventory of a product. Fill `demand_product` with the
  product ID; leave `channel` and `supply_product` blank.

Quantities must be nonnegative numeric values. Omit zero rows or include them
with quantity `0`; the evaluator aggregates rows by their valid dimensions.

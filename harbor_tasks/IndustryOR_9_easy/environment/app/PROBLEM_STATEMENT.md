# Toy Monthly Product Mix And Fulfillment Plan

A toy manufacturer must plan one month of production, outsourcing, sales, and
ending inventory for a compact catalog of toy SKUs. The company serves multiple
sales channels with different realized price multipliers, and it can use both
internal production and limited outside supply.

Build a feasible, high-profit plan from the public data files. Net profit is
sales revenue minus internal production cost, outsourcing cost, and inventory
holding cost.

## Planning Rules

Internal production consumes labor hours and is limited by the monthly labor
capacity. Each product also has its own internal production cap.

Outsourced units are available by product up to the product-specific
outsourcing cap. Outsourced units can be sold in the same month or carried as
ending inventory, but they do not consume internal labor.

Sales are reported by product and channel. Sales to a channel cannot exceed
that channel's demand for the product. For each product, total sales across all
channels must satisfy the product fill-rate target over total listed demand.

Ending inventory for each product must reconcile beginning inventory, internal
production, outsourced supply, and all channel sales. Ending inventory consumes
warehouse space according to each product's space usage and must fit within the
monthly warehouse capacity.

Revenue for a sale depends on the product's base sales price and the channel's
price multiplier. Costs are read from the product table.

## Data Files

- `data/config.json`: environment name, labor capacity, warehouse capacity,
  feasibility tolerance, objective direction, and required solution columns.
- `data/products.csv`: product prices, labor requirements, internal unit cost,
  holding cost, beginning inventory, production cap, outsourcing cost,
  outsourcing cap, warehouse usage, and fill-rate target.
- `data/channels.csv`: sales channels and price multipliers.
- `data/demand.csv`: demand by channel and product.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, profit or cost summary, and any
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
variable,product,channel,quantity
```

Allowed `variable` values are:

- `production`: internal production for a product. Fill `product`; leave
  `channel` blank.
- `outsourcing`: outsourced supply for a product. Fill `product`; leave
  `channel` blank.
- `sales`: units sold for a product through a channel. Fill `product` and
  `channel`.
- `inventory`: ending inventory for a product. Fill `product`; leave
  `channel` blank.

Quantities must be nonnegative numeric values. Omit zero rows or include them
with quantity `0`; the evaluator aggregates rows by their valid dimensions.

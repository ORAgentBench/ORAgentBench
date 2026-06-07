# Foldable Table Monthly Fulfillment Plan

## Industrial Context

A foldable-table manufacturer is making a one-month fulfillment plan for three
SKUs. The planner can produce units internally, buy finished units from an
outsourcing partner, fulfill channel demand, and leave a limited amount of
ending inventory. The monthly plan must also respect component availability,
supplier batch terms, and channel contract commitments.

The objective is to maximize net profit. Revenue is earned on fulfilled sales.
Costs come from internal material and labor, outsourced finished goods, and
ending inventory holding.

## Data Dictionary

- `config.json`: labor capacity, warehouse capacity, total outsourcing cap,
  tolerances, and required solution columns.
- `products.csv`: SKU economics, internal production limits, initial inventory,
  space use, and fill-rate targets.
- `channels.csv`: channel descriptions and revenue multipliers.
- `demand.csv`: channel-product demand for the month.
- `outsourcing_terms.csv`: outsourced unit costs, product caps, minimum order
  sizes, and order multiples.
- `materials.csv`: shared component availability for internal production.
- `product_materials.csv`: component usage for one internally produced unit of
  each SKU.
- `channel_commitments.csv`: minimum sales commitments for channel-product
  contracts.

## Feasibility Rules

Submitted plans must respect product production caps, product outsourcing caps,
the total outsourcing cap, supplier minimum order and batch multiple rules,
total internal labor capacity, shared component availability, channel demand
limits, channel contract minimums, product fill-rate targets, inventory
conservation from initial stock plus supply minus sales, and total warehouse
space for ending inventory.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,product,channel,quantity
```

Allowed variables are `production`, `outsourcing`, `sales`, and `inventory`.
Use a blank `channel` for every variable except `sales`.

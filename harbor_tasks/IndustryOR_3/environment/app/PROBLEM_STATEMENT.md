# Agent Brief: Foldable Table S&OP Workforce Plan

You are an optimization agent supporting a foldable-table manufacturer in
building a 12-month sales-and-operations plan for calendar year 2026.

Before writing or running any solver code, first document the mathematical model
in `submissions/model.md`. The model should describe the planning sets,
parameters, decision variables, objective function, and all operational logic
needed to produce a feasible and profitable plan.

The final submission must include:

- `submissions/model.md`
- `submissions/solution.csv`
- `submissions/solve_log.md`

# Problem Statement

## Industrial Context

The manufacturer produces and sells multiple foldable-table SKUs through several
sales channels. The original planning problem considered a simple six-month,
single-product setting with workforce levels, production, outsourcing,
inventory, backorders, hiring, firing, regular labor, and overtime. This
benchmark extends that setting into a realistic multi-SKU, multi-plant
sales-and-operations planning problem.

The company sells five finished table products:

- `TBL_STD`: standard banquet folding table.
- `TBL_COMPACT`: compact apartment folding table.
- `TBL_TRAINING`: training-room flip-top table.
- `TBL_OUTDOOR`: weather-resistant outdoor folding table.
- `TBL_PREMIUM`: premium conference folding table.

Demand is forecast by month, product, and sales channel. The planning team must
decide how to staff plants, how much to produce internally, when to use overtime,
which plant-product campaigns to activate, how much to outsource, how much demand
to fulfill, how much inventory to carry, and how much backorder to leave at the
end of each month.

The goal is to produce a monthly operating plan that maximizes total net profit
over the 12-month horizon while satisfying production, labor, outsourcing,
inventory, service, and policy requirements.

## Business Objective

The plan should maximize total net profit.

Revenue is earned only when demand or prior backorders are fulfilled through
sales. Producing a unit does not by itself generate revenue.

The model should account for the following economic components:

- sales revenue by channel and product,
- regular wage cost for all active workers,
- overtime wage cost for overtime production labor hours,
- in-house raw material cost,
- hiring cost,
- firing cost,
- fixed monthly plant overhead,
- plant-product campaign setup cost,
- outsourced finished-goods purchase cost,
- fixed supplier activation cost,
- inventory holding cost,
- backorder carrying cost.

Regular wages are paid for all active workers for the standard monthly hours,
regardless of how much labor capacity is actually used. Overtime wages are
charged only for overtime production labor hours that are used.

## Planning Decisions

The plan must determine the following decisions for each relevant month,
product, plant, supplier, and channel:

- end-of-month workforce at each plant,
- monthly hires and fires at each plant,
- regular-time production by plant and product,
- overtime production by plant and product,
- whether each plant-product campaign is active,
- whether each outsourcing supplier is activated,
- outsourced quantity by supplier and product,
- sales fulfilled by channel and product,
- ending backorders by channel and product,
- ending inventory by product.

Workforce, hiring, and firing are integer worker counts. Setup and supplier-use
decisions are binary. Production, outsourcing, sales, inventory, and backorder
quantities are operational quantity decisions.

## Operating Logic

### Workforce and Labor

Each plant carries a workforce from month to month. The workforce at the end of
a month reflects the previous month’s workforce, plus hires, minus fires. January
starts from the initial workforce provided for each plant.

Each plant has lower and upper limits on its monthly workforce. Hiring and firing
actions also have monthly caps. The plan must stay within these workforce limits
while providing enough labor capacity for the chosen production schedule.

Regular-time production uses the regular labor hours available from active
workers, adjusted by plant efficiency and monthly availability. Overtime
production uses a separate overtime-hour allowance, also adjusted by plant
overtime efficiency and monthly overtime availability.

Each unit produced consumes product-specific labor hours, adjusted by the
productivity of the relevant plant-product combination. Regular-time and
overtime labor use at each plant must remain within the corresponding available
capacity.

### In-House Production and Campaigns

A plant can produce a product only if that plant-product combination is listed as
feasible in the data. Some combinations become qualified only after a specified
month, and production is not allowed before qualification.

If a plant produces a product in a month, the corresponding plant-product
campaign setup must be active. Once active, the campaign must satisfy the
minimum batch size for that plant-product combination. Production must also stay
within the applicable monthly campaign capacity, adjusted by the plant’s monthly
availability.

A setup cost is incurred whenever a plant-product campaign is active.

### Outsourcing

The company may purchase finished goods from approved outsourcing suppliers.

A supplier can provide outsourced units in a month only if that supplier is
activated for the month. If a supplier is activated, its total outsourced volume
must satisfy the supplier’s minimum monthly usage requirement and must not exceed
the supplier’s monthly total capacity. Activating a supplier incurs a fixed
monthly cost.

Supplier-product feasibility is also limited. A product may be outsourced from a
supplier only if the supplier is approved for that product and the supplier has
reached the required qualification month. Even when the supplier is active, the
outsourced quantity of each product must remain within that supplier-product
monthly capacity.

Across the full planning horizon, each product’s total outsourced quantity must
not exceed its allowed share of total fulfilled sales.

### Inventory and Warehouse Use

For each product, ending inventory is carried month to month. Inventory increases
through regular production, overtime production, and outsourced supply, and
decreases through fulfilled sales.

January begins with the initial finished-goods inventory provided in the data.

Ending inventory consumes warehouse space according to each product’s warehouse
space requirement. In every month, total warehouse space used by all products
must stay within the available warehouse capacity.

At the end of December, each product must meet its required terminal minimum
inventory level.

### Demand, Backorders, and Service

Demand is defined by month, sales channel, and product. Sales represent fulfilled
demand or recovery of prior backorders.

For each channel-product combination, ending backorders carry forward from month
to month. Backorders increase when demand is not fulfilled and decrease when
sales are made. Initial backorders are zero, and all backorders must be cleared
by the end of December.

Monthly backorders must stay within the service limit for each channel-product
pair. The model must also meet each channel-product minimum fill-rate requirement
over the full planning horizon.

Some channel-product-month combinations have special fulfillment windows. These
commitments require a minimum fraction of the current month’s demand to be served
within that same month, rather than relying only on later backorder recovery.

### Additional Operating Policies

In addition to the core production and fulfillment logic, the plan must honor the
extra policy rules provided in the additional rule files.

Promotion commitments require specified sales quantities or sales fractions to be
fulfilled directly in the campaign month.

Warehouse zone rules restrict how much inventory from selected product families
can be stored in particular warehouse zones.

Family changeover and tooling-budget rules limit how many campaigns within a
product family can be active at a plant in the same month, reflecting tooling,
changeover, and scheduling constraints.

## Data Files

`data/config.json` provides global planning settings, including standard monthly
regular hours per worker, maximum overtime hours per worker, wage rates, solver
gap requirements, and the required solution schema.

`data/months.csv` defines the 2026 planning months, their chronological order,
quarters, and season labels.

`data/products.csv` describes the table SKUs, including sales price, raw material
cost, labor requirement, inventory holding cost, backorder cost, warehouse space
use, terminal inventory requirement, and maximum allowed outsourcing share.

`data/channels.csv` defines sales channels, including channel-specific price
multipliers and backorder penalty multipliers.

`data/plants.csv` describes each production site, including initial workforce,
workforce bounds, hiring and firing caps, hiring and firing costs, labor
efficiency factors, raw-material cost multipliers, and fixed monthly overhead.

`data/plant_product_parameters.csv` defines feasible plant-product production
combinations, qualification timing, minimum batch sizes, monthly campaign caps,
setup costs, and productivity multipliers.

`data/plant_month_availability.csv` gives monthly plant availability factors for
regular-time and overtime capacity.

`data/outsourcing_suppliers.csv` lists the external finished-goods suppliers and
their fixed monthly activation costs.

`data/supplier_month_capacity.csv` gives each supplier’s monthly total capacity
and minimum monthly usage requirement when activated.

`data/supplier_product_terms.csv` defines which suppliers can provide which
products, including unit costs, product-specific capacities, qualification
months, and allowed-status flags.

`data/demand.csv` provides monthly forecast demand by channel and product.

`data/initial_inventory.csv` gives finished-goods inventory available at the
start of January.

`data/warehouse_capacity.csv` provides monthly warehouse space capacity.

`data/service_rules.csv` defines monthly backorder limits and full-horizon
fill-rate requirements by channel and product.

`data/fulfillment_windows.csv` lists special channel-product-month commitments
that require a minimum amount of current-month demand to be fulfilled in the
same month.

Additional operating rules are provided in:

- `promotion_commitments.csv`
- `warehouse_zone_capacity.csv`
- `family_changeover_budget.csv`

These files introduce promotion fulfillment requirements, warehouse-zone
capacity restrictions, and product-family campaign limits.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,product,plant,supplier,channel,quantity
workforce,2026-01,,P_NORTH,,,520
hire,2026-01,,P_NORTH,,,0
fire,2026-01,,P_NORTH,,,0
regular_production,2026-01,TBL_STD,P_NORTH,,,1000
overtime_production,2026-01,TBL_STD,P_NORTH,,,0
setup,2026-01,TBL_STD,P_NORTH,,,1
supplier_use,2026-01,,,S_FAST,,1
outsourcing,2026-01,TBL_STD,,S_FAST,,500
sales,2026-01,TBL_STD,,,C_RETAIL,1200
backorder,2026-01,TBL_STD,,,C_RETAIL,0
inventory,2026-01,TBL_STD,,,,8000
```

Allowed variables are:

- `workforce`, `hire`, `fire`
- `regular_production`, `overtime_production`, `setup`
- `supplier_use`, `outsourcing`
- `sales`, `backorder`, `inventory`

Use blank fields where a dimension does not apply.

Additional real operating rules are published in `promotion_commitments.csv`, `warehouse_zone_capacity.csv`, and `family_changeover_budget.csv`. Promotion windows require direct sales in the campaign month, warehouse zones cap selected product-family inventory, and plant-month tooling budgets limit simultaneous active campaigns within a family.

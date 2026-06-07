# Problem Statement

You are an optimization agent helping Meridian Components build a six-month
production and shipment plan for a small discrete-parts factory.

## Industrial Context

Meridian Components produces engineered parts for standard, priority, and
aftermarket customers. Each finished unit must pass through two manufacturing
stages: machining process A and finishing process B.

The factory operates two A-stage machines and three B-stage machines. Not every
product can run on every machine, and each eligible product-machine-stage route
has its own processing time. The planning team must decide how to use this
limited machine capacity over six months while also managing setup activity,
quality-release delays, finished-goods inventory, customer shipments, and
material availability.

A good plan may build product ahead of demand, but early production has
consequences: it consumes machine capacity and materials, may be affected by
route-specific yields, can wait in the quality-release pipeline, and may create
finished-goods holding cost after release.

The plan should maximize total profit while satisfying machine eligibility,
capacity, setup, campaign, inventory, quality-release, material, service,
contract, and channel-mix requirements.

## Planning Decisions

For each month, stage, machine, and product, decide how many units to process.

For each month, product, and customer channel, decide how many finished units to
ship.

For each month and product, decide whether the product setup campaign is active.

Finished-goods inventory, unreleased quality-pipeline stock, campaign starts,
and campaign continuations are implied by the production, shipment, and setup
decisions. They do not need separate output rows, but they must be represented
correctly in the model logic.

The objective is to maximize total profit, accounting for:

- shipment revenue,
- raw material cost,
- regular machine processing cost,
- overtime premium,
- product setup cost,
- finished-goods holding cost,
- campaign restart penalty cost.

## Data Dictionary

`data/config.json`

- Solver settings, evaluator tolerances, and the required solution schema.

`data/months.csv`

- The six planning months, chronological order, reporting quarter, and business
  context.

`data/products.csv`

- Product identifiers, product-family classification, unit prices, raw material
  costs, and business context.

`data/channels.csv`

- Customer channels and channel-specific price multipliers.

`data/machines.csv`

- Machine identifiers, manufacturing stage, regular processing cost, overtime
  premium, and operating context.

`data/process_routes.csv`

- Eligible product-machine-stage processing routes and the machine hours needed
  per processed unit.

Only routes listed in this file may be used for production.

`data/machine_month_capacity.csv`

- Monthly regular-hour and overtime-hour availability for each machine.

`data/materials.csv`

- Material identifiers and material descriptions.

`data/material_bom.csv`

- Material requirements for each product.

`data/material_availability.csv`

- Monthly material availability limits.

`data/demand.csv`

- Maximum monthly demand by product and customer channel.

`data/channel_service_rules.csv`

- Minimum service requirements by product and customer channel.

`data/setup_rules.csv`

- Product setup costs, minimum campaign size, and maximum campaign size.

`data/machine_setup_hours.csv`

- Machine-hour load created when a product setup is active.

`data/finished_goods_inventory_policy.csv`

- Initial finished-goods inventory, maximum ending inventory, final safety-stock
  requirements, and holding costs.

`data/quality_release_rules.csv`

- Product-specific quality-release lags and maximum unreleased good units that
  may wait in the release pipeline.

`data/route_yield_rates.csv`

- Route-specific good-yield rates for B-stage production.

`data/campaign_transition_rules.csv`

- Campaign start and continuation rules, including initial active status,
  cold-start crew usage, continuation crew usage, restart penalties, and minimum
  run lengths.

`data/setup_crew_capacity.csv`

- Monthly shared setup-crew capacity.

`data/channel_mix_windows.csv`

- Cumulative channel-share requirements for selected product-channel windows.

`data/material_reserve_rules.csv`

- Monthly material reserves that must remain unused after production
  consumption.

`data/family_campaign_limits.csv`

- Monthly limits on how many products in the same family may have active
  campaigns.

`data/contract_commitments.csv`

- Cumulative shipment commitments over specified product-channel time windows.

`data/product_conflict_rules.csv`

- Cleaning or changeover conflicts between product setups in selected months.

`data/quality_context.csv`

- Quality and validation context explaining why some processing routes are
  limited.

`data/maintenance_notes.csv`

- Machine maintenance context. Capacity impacts are already reflected in the
  machine-month capacity data.

## Business Rules

Each finished unit must be processed through both manufacturing stages in the
same month. For every product and month, the amount processed through stage A
must match the gross amount completed through stage B.

Gross B-stage completion uses machine capacity and consumes materials. However,
only the good units that pass inspection can eventually become shippable
finished goods. Good units are determined using the yield rates for the selected
B-stage routes and become available only after the product's quality-release
lag.

Released finished-goods inventory carries forward from month to month. It
increases when good units are released from the quality pipeline and decreases
when shipments are made. Inventory must remain nonnegative, stay within product
storage limits, incur holding cost, and meet final safety-stock requirements.

Good units that have passed production but are still waiting for quality release
remain in the unreleased pipeline. This pipeline must stay within the product's
allowed cap.

Machine-hour usage is based on route processing times. Active product setups
also consume machine setup hours. For each machine and month, total processing
and setup-hour usage may exceed regular capacity only by using overtime, and
overtime cannot exceed the machine's listed monthly overtime limit.

Setup activity also drives campaign transitions. A product that becomes active
after being inactive is treated as a cold start, uses cold-start crew capacity,
incurs the restart penalty, and must remain active for its minimum run window.
A product that stays active from the previous month uses continuation crew
capacity. Total setup-crew usage must remain within the monthly shared crew
capacity.

Shipments are limited by channel demand and must satisfy the required service
fraction for each product-channel-month. Contract commitments impose additional
minimum cumulative shipment quantities over specified windows. Channel-mix
windows require selected channels to stay within their cumulative shipment-share
bounds for the relevant product and time window.

Material consumption is based on gross completed production and the product bill
of materials. Monthly material availability cannot be exceeded, and any required
material reserve must remain unused.

If a product is completed in a month, its setup must be active. When setup is
active, completed production must satisfy the product's minimum campaign size
and must not exceed its maximum campaign size.

Product-family campaign limits restrict how many products in the same family may
be active in a month. Product conflict rules must also be respected when cleaning
or changeover constraints prevent certain setups from being active together.

The submitted plan should be a feasible production, shipment, and setup plan
with maximum total profit.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,stage,machine,product,channel,quantity
production,2026-01,A,A1,CORE_I,,120
production,2026-01,B,B1,CORE_I,,120
shipment,2026-01,,,CORE_I,STANDARD,120
setup,2026-01,,,CORE_I,,1
```

Production and shipment quantities are finished units. `setup` rows are binary
and must use `0` or `1` in the same `quantity` column.
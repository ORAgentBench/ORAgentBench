# Problem Statement

You are an optimization agent helping Meridian Components build a six-month
production and shipment plan for a small discrete-parts factory.

## Industrial Context

Meridian Components manufactures engineered parts for standard, priority, and
aftermarket customers. Each finished unit must pass through two manufacturing
stages: machining process A and finishing process B.

The factory operates two A-stage machines and three B-stage machines. Products
cannot necessarily run on every machine, and each eligible product-machine-stage
route has its own processing time. The planning team must decide how to use this
limited production network over six months while managing customer shipments,
setup activity, material availability, quality-release timing, and finished-goods
inventory.

A feasible plan may build product ahead of shipment demand, but doing so uses
machine capacity and materials, may generate yield losses, may create unreleased
quality-pipeline inventory, and may incur finished-goods holding cost after
release.

The plan should maximize total profit while satisfying production eligibility,
machine capacity, overtime, setup, campaign transition, material reserve,
quality-release, inventory, service, contract, channel-mix, and product-conflict
requirements.

## Planning Decisions

For each month, manufacturing stage, machine, and product, decide how many units
to process.

For each month, product, and customer channel, decide how many finished units to
ship.

For each month and product, decide whether the product setup campaign is active.

Finished-goods inventory, unreleased quality-pipeline stock, campaign starts,
and campaign continuations do not need separate output rows, but the model must
track them internally because they affect feasibility and cost.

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

- Planning months, chronological order, reporting quarter, and business context.

`data/products.csv`

- Product identifiers, product-family classification, unit price, raw material
  cost, and product context.

`data/channels.csv`

- Customer channels and channel-specific price multipliers.

`data/machines.csv`

- Machine identifiers, manufacturing stage, regular processing cost, overtime
  premium, and machine context.

`data/process_routes.csv`

- Eligible product-machine-stage processing routes and machine hours required
  per processed unit.

Only listed routes may be used for production.

`data/machine_month_capacity.csv`

- Monthly regular-hour and overtime-hour availability for each machine.

`data/materials.csv`

- Material identifiers and material descriptions.

`data/material_bom.csv`

- Material requirements for each finished product.

`data/material_availability.csv`

- Monthly material availability limits.

`data/demand.csv`

- Maximum monthly demand by product and customer channel.

`data/channel_service_rules.csv`

- Minimum service requirements by product and customer channel.

`data/setup_rules.csv`

- Product setup costs, minimum campaign sizes, and maximum campaign sizes.

`data/machine_setup_hours.csv`

- Machine-hour load created when a product setup is active.

`data/finished_goods_inventory_policy.csv`

- Initial finished-goods inventory, maximum ending inventory, final safety-stock
  requirements, and holding costs.

`data/quality_release_rules.csv`

- Product-specific quality-release lags and maximum unreleased good units
  allowed in the quality pipeline.

`data/route_yield_rates.csv`

- Route-specific good-yield rates for B-stage production.

`data/campaign_transition_rules.csv`

- Campaign start and continuation rules, including initial campaign status,
  cold-start crew usage, continuation crew usage, restart penalties, and minimum
  run lengths.

`data/setup_crew_capacity.csv`

- Monthly shared setup-crew capacity.

`data/channel_mix_windows.csv`

- Cumulative shipment-share requirements for selected product-channel windows.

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

- Quality and validation context. Hard production eligibility is defined by the
  process-route data.

`data/maintenance_notes.csv`

- Machine maintenance context. Capacity impacts are already reflected in the
  machine-month capacity data.

## Business Rules

Every completed product must pass through both manufacturing stages in the same
month. For each product and month, the quantity processed through stage A must
match the gross quantity completed through stage B.

Gross B-stage completion consumes machine capacity and materials. Only the
portion that passes inspection can eventually become shippable finished goods.
Good units are determined from the B-stage route yields and become available for
shipment only after the product's quality-release lag.

Released finished-goods inventory carries forward from month to month. It
increases when good units are released from the quality pipeline and decreases
when shipments are made. Inventory must remain nonnegative, stay within product
storage limits, incur holding cost, and meet final safety-stock requirements.

Good units that have passed production but are still waiting for quality release
remain in the unreleased pipeline. This pipeline must stay within the product's
allowed cap.

Machine-hour use is driven by route processing times. Active setups also consume
machine setup hours. For each machine and month, total processing and setup-hour
use may exceed regular capacity only through overtime, and overtime use cannot
exceed the machine's monthly overtime limit.

Setup activity determines campaign starts and continuations. A product that
becomes active after being inactive is treated as a cold start. Cold starts use
setup-crew capacity, incur a restart penalty, and require the campaign to remain
active for its minimum run window. A campaign that remains active from the prior
month uses continuation crew capacity. Total setup-crew use must remain within
the monthly shared crew capacity.

Shipments cannot exceed channel demand and must satisfy the required service
fraction for each product-channel-month. Contract commitments impose additional
minimum cumulative shipment quantities over specified windows. Channel-mix
windows require selected channels to stay within their allowed cumulative share
of shipments for the relevant product and time window.

Material consumption is based on gross completed production and the product bill
of materials. Monthly material availability cannot be exceeded, and any required
material reserve must remain unused.

If a product is completed in a month, its setup must be active. When setup is
active, completed production must satisfy the product's minimum campaign size
and must not exceed its maximum campaign size.

Product-family campaign limits restrict how many products in the same family may
be active in a month. Product conflict rules must also be respected when
cleaning or changeover constraints prevent certain product setups from being
active together.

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
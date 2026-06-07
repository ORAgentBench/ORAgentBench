# Problem Statement

## Industrial Context

Meridian Components produces engineered parts for standard, priority, and
aftermarket customers. Each finished unit must pass through two stages:
machining process A and finishing process B. The factory has two A-stage
machines and three B-stage machines. Not every product can run on every machine,
and each eligible product-machine-stage combination has its own processing
time.

The original seed problem asks for a profit-maximizing product mix for three
products and five machines under eligibility and machine-hour limits. This task
keeps that core but turns it into a six-month customer-order planning problem.
The planning packet now also includes finished-goods inventory policies,
quality-release lag, route-specific good yields, setup-hour loads, campaign
restart rules, shared setup-crew capacity, material reserve rules, and customer
channel-mix windows. A good plan may build ahead of shipment demand, but it
must pay the capacity, material, yield-loss, release-pipeline, and holding-cost
consequences.

## Planning Decisions

For each month, stage, machine, and product, decide how many units to process.
For each month, product, and channel, decide how many units to ship. For each
month and product, decide whether the product setup is active. Finished-goods
inventory, unreleased quality-pipeline stock, campaign starts, and campaign
continuations are implied by production, shipment, and setup rows; they do not
need their own output rows.

The objective is to maximize:

```text
shipment revenue
- raw material cost
- regular machine processing cost
- overtime premium
- product setup cost
- finished-goods holding cost
- campaign restart penalty cost
```

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `binary_tolerance`: evaluator tolerances.
- `solution_columns`: exact required solution schema.

`data/months.csv`

- `month`: planning month.
- `period_index`: chronological order.
- `quarter`: reporting quarter.
- `business_note`: context.

`data/products.csv`

- `product_id`: product key.
- `seed_family`: seed product lineage.
- `product_family`: family used for monthly campaign limits.
- `unit_price`: base sale price per unit before channel multiplier.
- `raw_material_cost`: non-bottleneck purchased material cost per unit.
- `business_note`: context.

`data/channels.csv`

- `channel_id`: customer channel.
- `price_multiplier`: multiplier applied to product unit price.
- `business_note`: context.

`data/machines.csv`

- `machine_id`: machine key.
- `stage`: `A` or `B`.
- `machine_name`: descriptive name.
- `regular_cost_per_hour`: regular processing cost.
- `overtime_premium_per_hour`: additional overtime cost.
- `business_note`: context.

`data/process_routes.csv`

- `stage`, `machine_id`, `product_id`: eligible processing route key.
- `hours_per_unit`: machine hours needed per processed unit.
- `route_note`: context.

Only rows listed here are eligible.

`data/machine_month_capacity.csv`

- `month`, `machine_id`: capacity key.
- `regular_hours`: regular machine hours.
- `overtime_hours`: maximum overtime hours.
- `availability_note`: context.

`data/materials.csv`

- `material_id`: material key.
- `material_name`: descriptive name.
- `context_note`: context.

`data/material_bom.csv`

- `product_id`, `material_id`: bill-of-material key.
- `units_per_finished_unit`: material units consumed per shipped unit.

`data/material_availability.csv`

- `month`, `material_id`: availability key.
- `available_units`: maximum units available.

`data/demand.csv`

- `month`, `product_id`, `channel_id`: demand key.
- `max_demand_units`: maximum units that can be shipped to the channel.

`data/channel_service_rules.csv`

- `channel_id`, `product_id`: service rule key.
- `min_service_fraction`: minimum fraction of demand that must be shipped.

`data/setup_rules.csv`

- `product_id`: product key.
- `setup_cost`: cost if setup is active in a month.
- `min_campaign_units`: minimum monthly completed production when active.
- `max_campaign_units`: maximum monthly completed production when active.

`data/machine_setup_hours.csv`

- `stage`, `machine_id`, `product_id`: setup-load key.
- `setup_hours`: machine hours consumed when that product setup is active in a
  month.

`data/finished_goods_inventory_policy.csv`

- `product_id`: product key.
- `initial_inventory`: finished goods available before the first planning
  month.
- `max_ending_inventory`: maximum end-of-month inventory storage.
- `final_min_inventory`: minimum inventory required after the last planning
  month.
- `holding_cost_per_unit_month`: inventory carrying cost applied to
  end-of-month inventory.

`data/quality_release_rules.csv`

- `product_id`: product key.
- `release_lag_months`: number of months between gross completion and release
  into shippable finished goods.
- `max_unreleased_good_units`: maximum good units waiting in the release
  pipeline at the end of any month.

`data/route_yield_rates.csv`

- `stage`, `machine_id`, `product_id`: B-stage route key.
- `good_yield`: fraction of gross B-stage completed units that pass inspection
  and eventually become released finished goods.

`data/campaign_transition_rules.csv`

- `product_id`: product key.
- `initial_active`: whether the product campaign is considered active before
  the first planning month.
- `cold_start_crew_units`: setup-crew load when a product becomes active after
  being inactive.
- `continuation_crew_units`: setup-crew load when a product remains active
  from the previous month.
- `restart_penalty_cost`: cost charged for a cold-start campaign.
- `min_run_months`: minimum number of consecutive active months after a
  campaign start, truncated at the planning horizon.

`data/setup_crew_capacity.csv`

- `month`, `crew_group`: shared setup-crew capacity key.
- `available_units`: maximum crew units available for campaign starts and
  continuations.

`data/channel_mix_windows.csv`

- `mix_id`: channel-mix rule key.
- `start_month`, `end_month`: inclusive window.
- `product_id`, `channel_id`: product and channel being controlled.
- `min_share`, `max_share`: lower and upper bounds on that channel's share of
  total shipments for the product over the window.

`data/material_reserve_rules.csv`

- `month`, `material_id`: reserve key.
- `min_unused_units`: minimum amount of the material that must remain unused
  after production consumption in that month.

`data/family_campaign_limits.csv`

- `month`, `product_family`: campaign limit key.
- `max_active_products`: maximum active products in the family that month.

`data/contract_commitments.csv`

- `contract_id`: contract key.
- `start_month`, `end_month`: inclusive window.
- `product_id`, `channel_id`: commitment key.
- `min_total_units`: minimum cumulative shipments over the window.

`data/product_conflict_rules.csv`

- `month`, `product_id`, `conflict_product_id`: cleaning conflict key.
- `max_simultaneous_setups`: maximum number of the two products that may be
  active together. A value of `1` means they may not both be set up that month.

`data/quality_context.csv`

- quality and validation context. This table helps explain why process routes
  are sparse, but hard eligibility rules are in `process_routes.csv`.

`data/maintenance_notes.csv`

- machine maintenance context. Capacity impacts are already reflected in
  `machine_month_capacity.csv`.

## Business Rules

For every month and product, total A-stage processed units must equal gross
B-stage processed units. Gross B-stage completion consumes material and machine
capacity, but only good units can eventually enter shippable inventory. Good
units are computed from the B-stage route yield table and become available only
after the product's quality-release lag. End-of-month released inventory is the
previous released inventory plus newly released good units minus shipments; it
must stay nonnegative, respect storage limits, incur holding cost, and meet
final safety-stock targets. Unreleased good units waiting in the quality
pipeline must also respect the product cap.

Machine-hour usage is computed from `hours_per_unit` in `process_routes.csv`.
Active product setups also consume the machine hours listed in
`data/machine_setup_hours.csv`. For each machine and month, total usage may
exceed regular hours only by using overtime, and overtime is limited by the
listed `overtime_hours`.

Setup activity also determines campaign starts and continuations. A product
that is active after being inactive is a cold start, pays the restart penalty,
uses cold-start crew units, and must stay active through its minimum run
window. A product that remains active from the prior month uses continuation
crew units. Monthly setup-crew use may not exceed the public crew capacity.

Shipments are bounded by demand and must satisfy the service fraction for each
channel-product-month. Contract commitment windows impose additional cumulative
minimums. Channel-mix windows impose cumulative share bounds for selected
product-channel pairs.

Material consumption is based on gross completed production and the bill of
materials. Monthly material availability may not be exceeded, and the listed
material reserve must remain unused.

If a product is completed in a month, its setup must be active. If setup is
active, the monthly completed amount must respect that product's minimum and
maximum campaign size. Family-level setup caps and product cleaning-conflict
rules also apply.

Submit the feasible production, shipment, and setup plan with maximum total
profit.

# Agent Brief: Regional Bulk Materials Supply Plan

You are an optimization agent helping a regional manufacturer build a six-month
operations plan.

Before writing or running solver code, you must first produce a mathematical
model in `submissions/model.md`. At minimum, the model must define:

- sets and indices,
- parameters read from each data file,
- decision variables, including all binary variables,
- objective function,
- all core operational constraints,
- all exception-rule constraints from the special business-rule tables.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. The solve log should explain how your `PySCIPOpt` code
corresponds to the model. Do not skip directly to ad hoc data manipulation, a
pure-Python heuristic, or a non-SCIP/PySCIPOpt solver.

The company operates multiple plants that make three grades of a homogeneous bulk
product. Production consumes raw materials according to a product-specific bill
of materials. Product moves from plants to distribution centers, and then from
distribution centers to contract customers. Distribution centers may carry
inventory by product between months.

Transportation lanes have both variable cost and fixed activation cost. If a
lane is activated in a month, the shipped tonnage on that lane must respect both
the monthly capacity and the minimum shipment size.

Customer demand should be met whenever possible. Unmet demand is allowed but
heavily penalized as lost-margin emergency supply and is restricted by monthly
and horizon service-level requirements.

Several nonstandard business rules are intentionally provided as data rather
than prose-only exceptions. These are part of the optimization model, not
post-processing suggestions.

# Problem Statement

## Industrial Context

A bulk-materials manufacturer is planning six months of supply for contract
customers. The company produces three product grades:

- `BINDER_STD`: standard cementitious binder.
- `BINDER_LOWCO2`: lower-carbon blended binder.
- `BINDER_FASTSET`: rapid-setting high-early-strength binder.

The product is measured in tons. Four plants procure raw materials, convert
them into finished product grades, and ship finished goods to five distribution
centers. The distribution centers store inventory by product and serve eight
customer regions with monthly demand commitments.

The operating team needs a cost-minimizing plan that decides:

- whether each plant should be open and whether it starts up each month,
- whether each plant-product production campaign should be set up each month,
- how much of each product each plant should make on regular time and overtime,
- how much raw material each plant should procure each month,
- which plant-to-DC and DC-to-customer lanes should be activated,
- how much of each product to ship on each activated lane,
- how much inventory of each product to hold at each distribution center,
- how much demand, if any, to leave short by customer, product, and month.

Shortage is allowed only to keep the model always feasible and should be
interpreted as emergency procurement, lost margin, or service failure.

The planning team also maintains several exception-rule tables. They capture
real contract and operational details that do not fit a plain textbook
production-distribution model. Treat these tables as binding constraints.

## Data Dictionary

`data/months.csv`

- `month`: planning period label.
- `period_index`: chronological order.

`data/products.csv`

- `product_id`: finished product grade.
- `inventory_holding_multiplier`: product multiplier on DC holding cost.
- `shortage_penalty_multiplier`: product multiplier on customer shortage penalty.

`data/materials.csv`

- `material_id`: raw material identifier.
- `description`: business description.

`data/material_bom.csv`

- `product_id`, `material_id`: bill-of-materials key.
- `tons_material_per_ton_product`: material tons consumed per finished ton.

`data/plants.csv`

- `plant_id`: production site.
- `city`: site description.
- `regular_capacity_tons`: nominal monthly regular capacity resource.
- `overtime_capacity_tons`: nominal monthly overtime capacity resource.
- `min_run_tons`: minimum finished tons if the plant is open.
- `fixed_operating_cost`: monthly fixed cost if the plant is open.
- `startup_cost`: cost when a plant transitions from closed to open.
- `initial_open`: whether the plant was open before the horizon.
- `min_uptime_months`: minimum months a plant must stay open after startup.

`data/plant_product_costs.csv`

- `plant_id`, `product_id`: plant-product capability key.
- `regular_conversion_cost_per_ton`: conversion cost for regular-time production.
- `overtime_premium_cost_per_ton`: additional cost for overtime production.
- `regular_capacity_consumption_per_ton`: regular capacity units per finished ton.
- `overtime_capacity_consumption_per_ton`: overtime capacity units per finished ton.
- `process_co2_kg_per_ton`: production-process emissions per finished ton.

`data/plant_product_rules.csv`

- `plant_id`, `product_id`: plant-product rule key.
- `qualified_from_month`: first month in which the product may be produced at the plant.
- `min_batch_tons_if_produced`: minimum monthly production if that plant-product campaign is set up.
- `max_monthly_output_tons`: campaign-level production cap.
- `setup_cost_per_month`: fixed cost if the campaign is set up.
- `rule_note`: business explanation.

`data/material_supply.csv`

- `month`, `plant_id`, `material_id`: monthly plant-material supply key.
- `max_purchase_tons`: maximum raw material that can be procured.
- `purchase_cost_per_ton`: raw material purchase cost.
- `material_co2_kg_per_ton`: upstream raw material emissions factor.

`data/material_contracts.csv`

- `month`, `plant_id`, `material_id`: contract key.
- `min_purchase_tons_if_open`: minimum procurement required if the plant is open.
- `rule_note`: business explanation.

`data/distribution_centers.csv`

- `dc_id`: depot identifier.
- `city`: depot description.
- `storage_capacity_tons`: maximum end-of-month inventory across products.
- `holding_cost_per_ton_month`: base inventory holding cost.
- `inbound_throughput_tons`: maximum received tons per month across products.
- `outbound_throughput_tons`: maximum shipped tons per month across products.

`data/customers.csv`

- `customer_id`: customer region.
- `city`: region description.
- `segment`: business segment.
- `shortage_penalty_per_ton`: base penalty for unmet demand.

`data/demand.csv`

- `month`, `customer_id`, `product_id`: demand key.
- `demand_tons`: committed demand.

`data/plant_month_availability.csv`

- `regular_capacity_factor`: monthly factor applied to regular capacity.
- `overtime_capacity_factor`: monthly factor applied to overtime capacity.
- Values below 1 represent maintenance, labor constraints, or reliability derates.

`data/plant_to_dc_routes.csv`

- `plant_id`, `dc_id`: inbound transportation lane.
- `transport_cost_per_ton`: variable freight cost per shipped ton.
- `monthly_capacity_tons`: total lane capacity across products.
- `transport_co2_kg_per_ton`: transportation emissions factor.
- `fixed_cost_per_month`: fixed cost if the lane is activated.
- `min_shipment_tons_if_used`: minimum total shipment if the lane is activated.

`data/dc_to_customer_routes.csv`

- `dc_id`, `customer_id`: outbound transportation lane.
- `transport_cost_per_ton`: variable freight cost per shipped ton.
- `monthly_capacity_tons`: total lane capacity across products.
- `transport_co2_kg_per_ton`: transportation emissions factor.
- `fixed_cost_per_month`: fixed cost if the lane is activated.
- `min_shipment_tons_if_used`: minimum total shipment if the lane is activated.

`data/safety_stock.csv`

- `month`, `dc_id`, `product_id`: distribution-center product safety-stock key.
- `min_inventory_tons`: required end-of-month inventory.

`data/inventory_caps.csv`

- `month`, `dc_id`, `product_id`: product inventory-cap key.
- `max_inventory_tons`: maximum end-of-month inventory for special shelf-life or storage reasons.
- `rule_note`: business explanation.

`data/customer_service_requirements.csv`

- `customer_id`, `product_id`: service key.
- `min_horizon_fill_rate`: minimum six-month demand fill rate.
- `max_monthly_shortage_fraction`: maximum shortage fraction in any month.
- `priority_class`: business priority label.

`data/monthly_co2_budget.csv`

- `co2_budget_kg`: maximum total raw-material, production-process, and transportation emissions.

`data/route_product_exceptions.csv`

- `route_type`: either `plant_dc` or `dc_customer`.
- `from_id`, `to_id`, `product_id`: route-product key.
- `allowed`: `0` means this product cannot move on that route.
- `rule_note`: business explanation.

`data/customer_product_share_rules.csv`

- `customer_id`, `product_id`: customer-product key.
- `dc_ids`: semicolon-separated list of approved or preferred DCs.
- `min_horizon_share`: minimum share of delivered volume that must come from those DCs over the horizon.
- `rule_note`: business explanation.

`data/split_delivery_rules.csv`

- `month`, `customer_id`, `product_id`, `dc_id`: split-delivery key.
- `min_fraction_of_demand`: minimum fraction of that month demand that must be shipped from that DC.
- `rule_note`: business explanation.

## Business Exception Rules

The following rules are binding. They are included to reflect realistic
contract, quality, and handling constraints. They should be modeled explicitly
as optimization constraints, not handled as informal preferences or
post-processing checks.

### Plant-Product Campaign Rules

Use `data/plant_product_rules.csv`.

For each plant, product, and month:

- A plant may produce a product only in months greater than or equal to
  `qualified_from_month` for that plant-product pair.
- If the total production of a plant-product-month is positive, the corresponding
  plant-product campaign must be set up.
- If a campaign is set up, total production for that plant-product-month must be
  at least `min_batch_tons_if_produced`.
- If a campaign is set up, total production for that plant-product-month must
  not exceed `max_monthly_output_tons`.
- If a campaign is set up, `setup_cost_per_month` is incurred in the objective.
- Campaign setup is only meaningful when the plant itself is open.

The submitted solution should report this binary setup decision using
`product_setup` rows.

### Raw-Material Take-Or-Pay Rules

Use `data/material_contracts.csv`.

For each listed month, plant, and material:

- If the plant is open in that month, procurement of that material must be at
  least `min_purchase_tons_if_open`.
- If the plant is closed, this minimum does not apply.
- These minimums are in addition to the bill-of-materials balance and the
  material supply upper bounds.

### Product-Specific Inventory Caps

Use `data/inventory_caps.csv`.

For each listed month, distribution center, and product:

- End-of-month inventory of that product at that distribution center must not
  exceed `max_inventory_tons`.
- These caps are product-specific and are in addition to the distribution
  center's aggregate storage-capacity constraint.
- Rows are mainly used for short-shelf-life or special-handling products.

### Route-Product Exclusion Rules

Use `data/route_product_exceptions.csv`.

For each listed route and product:

- If `allowed` is `0`, that product cannot be shipped on that route in any
  month.
- `route_type = plant_dc` applies to plant-to-distribution-center shipments.
- `route_type = dc_customer` applies to distribution-center-to-customer
  shipments.
- These exclusions are product-specific; other products may still use the same
  route if they are not excluded.

### Customer-Product Sourcing Share Rules

Use `data/customer_product_share_rules.csv`.

For each listed customer and product:

- Across the full planning horizon, at least `min_horizon_share` of delivered
  volume for that customer-product pair must come from the listed `dc_ids`.
- The `dc_ids` field is semicolon-separated.
- The share is computed relative to delivered volume, not total demand. Shortage
  is handled separately through the demand-balance and service-level
  constraints.

### Month-Specific Split-Delivery Rules

Use `data/split_delivery_rules.csv`.

For each listed month, customer, product, and distribution center:

- Shipments from the listed distribution center to that customer for that product
  in that month must be at least `min_fraction_of_demand` times that
  customer-product-month demand.
- These requirements are in addition to the customer-product sourcing-share
  rules and normal demand-balance constraints.
- If multiple rows apply to the same customer-product-month, all listed minimum
  fractions must be satisfied simultaneously.

## Objective

Minimize total landed operating cost:

\[
\text{conversion cost}
+ \text{overtime premium}
+ \text{plant-product campaign setup cost}
+ \text{raw material purchase cost}
+ \text{plant fixed and startup costs}
+ \text{lane activation fixed costs}
+ \text{plant-to-DC freight}
+ \text{DC-to-customer freight}
+ \text{inventory holding cost}
+ \text{shortage penalty}.
\]

## Modeling Notes

Transportation and procurement realism is published in `transport_modes.csv`, `monthly_mode_capacity.csv`, and `material_contract_tiers.csv`. Shipment rows must include `mode_id`; evaluators check lane-mode eligibility, monthly rail/truck contract capacity and floor commitments, and selected material contract minimums.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Note: You must build and solve the model with `PySCIPOpt` and set
`SCIP relative gap = 0.0005`.

Your `solution.csv` must use this schema:

```csv
variable,month,item,from,to,mode_id,quantity_tons
regular_production,2026-01,BINDER_STD,P_NORTH,,,1000
overtime_production,2026-01,BINDER_LOWCO2,P_NORTH,,,0
ship_plant_dc,2026-01,BINDER_FASTSET,P_RIVER,D_CHICAGO,RAIL,500
```

Use one row per positive decision. You may include zero rows;

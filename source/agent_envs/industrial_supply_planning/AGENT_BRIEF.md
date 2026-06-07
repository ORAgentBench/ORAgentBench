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
post-processing suggestions. Read and model them carefully:

- plant-product qualification dates, minimum campaign batches, campaign caps, and setup costs,
- raw-material take-or-pay minimums,
- product-specific inventory caps for short-shelf-life product,
- route-product exclusions,
- customer-product sourcing-share commitments,
- month-specific split-delivery commitments.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/months.csv`
- `data/products.csv`
- `data/materials.csv`
- `data/material_bom.csv`
- `data/plants.csv`
- `data/plant_product_costs.csv`
- `data/plant_product_rules.csv`
- `data/material_supply.csv`
- `data/material_contracts.csv`
- `data/distribution_centers.csv`
- `data/customers.csv`
- `data/demand.csv`
- `data/plant_month_availability.csv`
- `data/safety_stock.csv`
- `data/inventory_caps.csv`
- `data/customer_service_requirements.csv`
- `data/monthly_co2_budget.csv`
- `data/plant_to_dc_routes.csv`
- `data/dc_to_customer_routes.csv`
- `data/route_product_exceptions.csv`
- `data/customer_product_share_rules.csv`
- `data/split_delivery_rules.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Note: You must build and solve the model with `PySCIPOpt` and set
`SCIP relative gap = 0.0005`.

Your `solution.csv` must use this schema:

```csv
variable,month,item,from,to,quantity_tons
regular_production,2026-01,BINDER_STD,P_NORTH,,1000
overtime_production,2026-01,BINDER_LOWCO2,P_NORTH,,0
regular_production,2026-01,BINDER_FASTSET,P_RIVER,,500
product_setup,2026-01,BINDER_FASTSET,P_RIVER,,1
procure_material,2026-01,CLINKER,P_NORTH,,880
plant_open,2026-01,,P_NORTH,,1
startup,2026-01,,P_NORTH,,0
use_plant_dc,2026-01,,P_NORTH,D_CHICAGO,1
ship_plant_dc,2026-01,BINDER_STD,P_NORTH,D_CHICAGO,1000
use_dc_customer,2026-01,,D_CHICAGO,C_MILWAUKEE,1
ship_dc_customer,2026-01,BINDER_STD,D_CHICAGO,C_MILWAUKEE,1000
inventory,2026-01,BINDER_STD,D_CHICAGO,,0
shortage,2026-01,BINDER_FASTSET,C_MILWAUKEE,,0
```

Use one row per positive decision. You may include zero rows; the evaluator
will ignore tiny numerical noise. `plant_open`, `startup`, `product_setup`,
`use_plant_dc`, and `use_dc_customer` are binary variables recorded in the same
`quantity_tons` column as `0` or `1`.

The environment is intended to be solved with `PySCIPOpt` in the local `or`
conda environment. You may write your own solver under `submissions/` or a
temporary working file, but the submitted artifacts are the three files listed
above.

## Success Criteria

- Product-specific production respects plant capability.
- Product setup decisions satisfy qualification dates, minimum campaign batches, campaign caps, and setup costs.
- Regular and overtime capacity share the plant's monthly availability-adjusted capacity.
- Open plants respect minimum operating load.
- Plant open/startup decisions satisfy startup and minimum-up-time logic.
- Raw material procurement equals bill-of-materials consumption and respects monthly supply limits.
- Raw material take-or-pay minimums are respected when a plant is open.
- Plant product output equals outbound plant-to-DC shipments by product.
- Activated lanes satisfy binary activation, capacity, and minimum-shipment constraints.
- Product-specific route exclusions are respected.
- Distribution center inventory balance holds by product and month.
- Distribution center storage and throughput limits are respected across products.
- Product-specific safety stock requirements are met.
- Product-specific inventory caps are respected.
- Every customer-product-month demand is either shipped from depots or recorded as shortage.
- Monthly and horizon service-level constraints are respected by customer and product.
- Customer-product sourcing-share and split-delivery commitments are respected.
- Monthly CO2 budgets include raw materials, production process, and transportation emissions.
- Objective cost is as low as possible.

Transportation and procurement realism is published in `transport_modes.csv`, `monthly_mode_capacity.csv`, and `material_contract_tiers.csv`. Shipment rows must include `mode_id`; evaluators check lane-mode eligibility, monthly rail/truck contract capacity and floor commitments, and selected material contract minimums.

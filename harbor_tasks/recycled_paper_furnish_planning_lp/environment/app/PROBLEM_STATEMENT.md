# Recycled Paper Furnish Planning
Plan furnish blending, paper-machine loading, inventory, and service recovery for a recycled-paper mill group.

## Planning setting

A recycled-paper producer must plan fiber procurement, furnish blends, machine loading, inventories, and limited service recovery for a sixteen-week planning horizon. Some fiber is contracted before quality and demand scenarios are known. After a scenario is known, the mill can buy additional spot fiber and adjust production, blends, inventories, and shortfalls.

The goal is to minimize expected operating cost plus a tail-risk charge for expensive scenarios. Costs include contracted fiber, spot fiber, machine conversion, energy, reject disposal, inventory holding, and shortage penalties.

## Operating rules

Fiber contract quantities are fixed across scenarios and must respect weekly source limits. Scenario spot purchases are limited by the scenario supply table.

Each paper machine can produce only the grades listed in the machine-grade table. Every tonne of production must be supported by furnish tonnes from allowed fiber sources. Some source-grade combinations are banned because of food-contact, adhesive, or optical-cleanliness rules.

Furnish blends must satisfy each grade's public quality requirements. These include brightness, strength, ash, stickies, and recycled-fiber share. Scenario quality tables adjust recovered-fiber quality and yield before those checks are applied.

Each paper machine has weekly production capacity, deinking chemical capacity, and effluent COD capacity. Weekly finished-goods inventory is limited by warehouse capacity. Shortfall is allowed only up to a small fraction of scenario demand, and final inventory targets must be met.

## Data

- `fiber_sources.csv`: fiber costs, base quality, reject rates, and yield rates.
- `product_grades.csv`: grade quality requirements, recycled-share limits, service penalties, holding costs, and final inventory targets.
- `machines.csv`: machine capacities and environmental limits.
- `machine_grade_capacity.csv`: feasible machine-grade production lanes.
- `source_grade_bans.csv`: prohibited fiber-grade combinations.
- `weeks.csv`: weekly energy, reject-disposal, and warehouse parameters.
- `base_demand.csv`: base demand by week and grade.
- `initial_inventory.csv`: starting inventory by grade.
- `fiber_contract_limits.csv`: first-stage weekly contract bounds and spot price premiums.
- `scenarios.csv`: scenario probabilities and market descriptors.
- `scenario_demand.csv`: scenario demand multipliers.
- `scenario_source_quality.csv`: scenario quality and yield adjustments.
- `scenario_spot_supply.csv`: scenario spot-fiber availability.
- `config.json`: tolerance, risk, and service settings.

## Submission schema

Write `/app/submissions/solution.csv` with exactly these columns:

`row_type,scenario_id,week,machine_id,grade_id,source_id,value`

Allowed row types:

- `contract`: first-stage fiber contract tonnes. Fill `week` and `source_id`; leave `scenario_id`, `machine_id`, and `grade_id` blank.
- `spot`: scenario spot fiber tonnes. Fill `scenario_id`, `week`, and `source_id`; leave `machine_id` and `grade_id` blank.
- `furnish`: scenario furnish tonnes consumed by a machine-grade-source combination.
- `production`: scenario production tonnes by machine and grade; leave `source_id` blank.
- `inventory`: scenario ending inventory tonnes by week and grade; leave `machine_id` and `source_id` blank.
- `shortfall`: scenario unmet demand tonnes by week and grade; leave `machine_id` and `source_id` blank.

You may omit zero-valued rows. Values must be finite and nonnegative.

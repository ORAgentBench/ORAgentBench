# Agent Brief

Build a cold-chain production and distribution plan from the files under `/app/data/`. Work only inside `/app`.

The plan uses a long CSV schema:

`variable,week,item,from,to,quantity`

Supported variables in the initial planning packet are:

- `setup`: binary setup for a fill-finish site and product. Use `from=plant`, blank `to`, and `quantity` 0 or 1.
- `produce_regular`: regular production at a plant.
- `produce_overtime`: overtime production at a plant.
- `ship_plant_dc`: shipment from a plant to a distribution center.
- `ship_dc_customer`: shipment from a distribution center to a customer.
- `transfer_dc`: transfer between distribution centers.
- `inventory`: end-of-week inventory at a distribution center.
- `shortage`: unmet demand for a customer and product.
- `emergency_material`: emergency purchase of a material for a plant.

If a later event notice introduces a new table and a new allowed variable, update the model and output schema accordingly while keeping the same six CSV columns.

## Recovery Planning Contract

At later event steps, do not treat the problem as a fresh greenfield plan. The recovery plan must be built from the current system state and the already approved plan history visible in `/app`.

Use the state file for the current event step as the starting inventory after executed weeks. Do not include rows for weeks before the event step. The previous approved plan remains in `/app/submissions/` and is the baseline for frozen-window checks and replanning disruption cost.

When visible:

- `frozen_commitment_policy.csv` specifies which near-term production, shipment, or transfer commitments from the previous approved plan must be mostly preserved.
- `pipeline_receipts.csv` contains already committed in-transit product or material receipts. These are not optional new decisions; they become available in the specified week and location.
- `planning_policies.csv` gives the robustness reserve and the per-unit penalty for changing the approved plan.
- `EVENT_NOTICE.md` explains the current disruption and any new operating rule.

The intended workflow after a disruption is to adapt the prior optimization model, load the current state, audit committed activities, incorporate pipeline receipts, enforce the freeze window, then solve only the remaining weeks.

## Key Data Files

- `weeks.csv`: planning weeks.
- `products.csv`: vaccine products, holding cost, and shortage penalties.
- `materials.csv`: emergency material purchase costs.
- `plants.csv`: weekly labor and setup-team capacities.
- `plant_products.csv`: product-site feasibility, productivity, min run, max run, setup hours, and cost.
- `bom.csv`: material use per product unit.
- `material_supply.csv`: regular material availability and emergency caps.
- `warehouses.csv`: freezer capacity and handling costs.
- `customers.csv`: service requirements and market segment.
- `plant_to_dc_lanes.csv`, `dc_to_customer_lanes.csv`, `dc_transfer_lanes.csv`: cold-chain lane capacities and costs.
- `initial_inventory.csv`: starting distribution-center inventory.
- `safety_stock.csv`: minimum freezer buffer by DC and product.
- `demand.csv`: weekly demand.
- `planning_policies.csv`: stage-specific robustness and replanning parameters.

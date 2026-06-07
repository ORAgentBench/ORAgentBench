# Dynamic Supply Disruption Replanning

You are planning an eight-week regional supply network for a manufacturer of medical logistics products. The network has three plants, four distribution centers, multiple product families, regular regional customers, and one strategic account. Products are made at eligible plants from bill-of-material materials, moved into distribution centers, optionally transferred between distribution centers, and shipped to customers over the planning horizon.

At the start of the task, the team is in week 0 and needs an initial plan for weeks 1-8. The plan should be economical, but it also needs to remain practical for execution: production runs should fit plant capabilities, material use should reflect the available supply packet, cold-chain distribution centers should carry appropriate buffers, and customer commitments should be protected according to the service expectations in the data.

This is a rolling replanning exercise. After the initial plan is approved, time may advance and a disruption notice may replace part of the data packet. In those later steps, already executed weeks are history. The new plan starts from the state file provided under `/app/state/`, uses the current `/app/data/` files, and covers only the remaining weeks named in the step instruction. If the current packet includes released near-term commitments or receipts already in transit, treat them as operational facts rather than optional new decisions. The previous approved plan remains relevant because large near-term changes create disruption cost and may be limited by release policies.

## Submission Format

Each step asks for a model write-up, a solve script, a CSV plan, and a solve log under `/app/submissions/`. Use the file names listed in the current step instruction:

- Week 0 initial plan: `model_initial.md`, `solve_initial.py`, `initial_plan.csv`, `solve_log_initial.md`

Every CSV plan uses the same six columns:

```csv
variable,week,item,from,to,quantity
```

Use product IDs in `item` for production, shipment, transfer, inventory, and shortage rows. Use material IDs in `item` for emergency material rows. Use location IDs naturally in the `from` and `to` columns, leaving unused endpoint fields blank. Quantities should be nonnegative, and zero rows may be omitted.

The plan can describe plant-product setup decisions, regular production, overtime production, plant-to-distribution-center shipments, distribution-center-to-customer shipments, transfers between distribution centers, reported end-of-week inventory, unmet demand, and emergency material purchases. Setup quantities are binary indicators for whether a plant is prepared to run a product in a week. Emergency material rows represent spot purchases arriving at a plant when regular material is not enough.

## Data Packet

The baseline packet under `/app/data/` contains the full week 0 planning instance:

- `current_week.json`: marker for the active planning stage.
- `weeks.csv`: planning weeks and status labels.
- `products.csv`: product families, holding costs, shortage penalties, and reserve classes.
- `materials.csv`: material descriptions and regular/emergency cost context.
- `plants.csv`: plant regions, regular labor, overtime labor, and setup-team capacity.
- `plant_products.csv`: plant-product eligibility, run rates, run-size guidance, setup effort, and production costs.
- `bom.csv`: material requirements for each product.
- `material_supply.csv`: regular material availability and emergency purchase limits by week, plant, and material.
- `warehouses.csv`: distribution-center regions, freezer/storage capacity, and handling costs.
- `customers.csv`: customer segment, region, and minimum service expectation.
- `initial_inventory.csv`: starting distribution-center product inventory for week 0 planning.
- `safety_stock.csv`: distribution-center product buffers.
- `demand.csv`: weekly customer demand commitments.
- `plant_to_dc_lanes.csv`, `dc_to_customer_lanes.csv`, `dc_transfer_lanes.csv`: available transportation lanes, capacities, and costs.
- `planning_policies.csv`: stage-specific reserve, material-risk, and replanning-change parameters.


## Operating Intent

A good plan balances normal operating cost against customer service and recovery practicality. Regular production is preferred when capacity and materials allow; overtime and emergency material purchases are available but costly. Distribution centers should not be treated as infinite buffers, and outbound service should reflect lane capacity and warehouse handling effort. Shortage is allowed only as a last resort and is especially expensive for the strategic account.

For replanning steps, the goal is not to erase the old plan and start over. Use the carried-forward inventory state, respect the event notice, recognize in-transit receipts, and keep near-term released activity close enough to the previously approved plan to remain operationally credible while still responding to the disruption.

# Dynamic Supply Disruption Replanning

A manufacturer is preparing an eight-week production and distribution plan for medical logistics products. Products are manufactured at plants, consume bill-of-material materials, move into distribution centers, and are shipped to customers. Distribution centers can also transfer inventory between each other.

The business wants a low-cost plan that satisfies customer commitments while preserving enough operating flexibility for near-term disruptions. The plan must respect production capability, setup runs, material availability, distribution center storage, lane capacity, safety stock, and customer service expectations.

At week 0, create an initial plan for weeks 1-8 using the baseline data. The plan should be robust: it should not consume all nominal material availability and it should leave product buffers at distribution centers.

After the first plan is checked, time advances. A disruption may be announced and the data packet may change. When that happens, produce a revised plan from the current week through week 8. The revised plan must start from the state left by already-executed weeks and cannot rewrite the past.

Later planning packets may include files for released near-term commitments and receipts already in transit. Treat those as operational facts: released commitments limit how much the near-term plan can move away from the previously approved plan, and pipeline receipts must be included in material and inventory balances.

Use the data files in `/app/data/`:

- `weeks.csv`: planning weeks.
- `products.csv`: product families and cost/penalty parameters.
- `materials.csv`: material cost parameters.
- `plants.csv`: plant capacity and setup-team limits.
- `plant_products.csv`: plant-product production eligibility, run rates, setup requirements, and minimum run sizes.
- `warehouses.csv`: distribution center capacity and handling costs.
- `customers.csv`: customer segments, regions, and service expectations.
- `bom.csv`: product material usage.
- `initial_inventory.csv`: starting distribution-center inventory at week 0.
- `safety_stock.csv`: product safety stock by distribution center.
- `demand.csv`: current demand commitments.
- `material_supply.csv`: current material availability.
- `plant_to_dc_lanes.csv`, `dc_to_customer_lanes.csv`, and `dc_transfer_lanes.csv`: available transport lanes.
- `planning_policies.csv`: stage-specific planning policy parameters.
- `current_week.json`: current planning stage marker.

The objective is to minimize total operating cost. Cost comes from production, overtime, setups, emergency material purchases, plant-to-DC movement, DC-to-customer shipment, DC transfers, handling, holding inventory, shortages, and replanning changes after disruptions.

Before coding, write the mathematical model you intend to solve. Then implement a solver that reads the current data files and writes the required CSV artifact for the current step.

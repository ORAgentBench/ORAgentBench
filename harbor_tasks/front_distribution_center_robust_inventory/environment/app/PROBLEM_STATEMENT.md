# Agent Brief

Plan tomorrow's opening inventory for a front distribution center that serves neighborhood grocery orders with uncertain basket demand. Read `/app/data`, write a complete mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.

# Front Distribution Center Robust Inventory

A same-day grocery operator is setting the opening stock for a small front distribution center before tomorrow's orders arrive. Orders arrive as common multi-item baskets, and demand has been summarized into several planning scenarios. The plan should choose SKU inventory in case-pack increments and show how many baskets would be fulfilled in each scenario.

The operator earns basket contribution when a complete basket can be fulfilled from the front distribution center. Missed baskets create lost-sales and customer-service penalties. Stock kept in the facility has holding and handling cost. Priority baskets also create a tail-risk penalty based on the largest priority-weighted shortfall observed in any demand scenario.

## Data

- `skus.csv`: SKU category, storage class, unit volume, margin, holding cost, case-pack size, minimum and maximum opening units, and fragile pick-face usage.
- `order_types.csv`: basket segment, contribution per fulfilled basket, lost-sales penalty per unserved basket, priority weight, and any contractual minimum fill rate.
- `order_composition.csv`: SKU quantities required by each basket type.
- `scenarios.csv`: scenario probability and demand condition label.
- `scenario_demand.csv`: basket demand by scenario.
- `storage_limits.csv`: available volume by storage class.
- `config.json`: total facility volume, fragile pick-face capacity, tail-risk penalty, and numerical tolerances.

## Planning Rules

Opening inventory must respect SKU case packs, SKU minimum/maximum bounds, storage-class capacity, total facility volume, and fragile pick-face capacity. A basket may be counted as fulfilled only when all of its component SKUs are available in that scenario. Scenario fulfillment may not exceed the scenario demand for that basket type. Priority basket types with a stated minimum fill rate must meet that fill rate in every scenario.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,sku_id,scenario_id,order_type_id,value`

Use:

- `stock` rows for opening SKU inventory. Put the SKU in `sku_id`; leave `scenario_id` and `order_type_id` blank.
- `fulfill` rows for scenario basket fulfillment. Put the scenario and order type in `scenario_id` and `order_type_id`; leave `sku_id` blank.

Values should be nonnegative integer quantities. Include one `stock` row for every SKU. Fulfillment rows with zero value may be omitted.

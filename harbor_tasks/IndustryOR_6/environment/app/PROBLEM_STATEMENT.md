# Contract Assembly Production Plan

A contract manufacturing group is building an eight-quarter production, subcontracting, inventory, and delivery plan for industrial drive assemblies. The company serves domestic framework contracts, export distributors, aftermarket customers, and a strategic OEM account. Demand is committed by quarter, customer segment, and finished assembly product.

The plant network has several production cells with different labor availability, overtime capacity, product qualifications, setup effort, and conversion economics. Finished goods can also be purchased from approved subcontractors when internal capacity or material supply is tight. In-house production consumes raw material kits from quarterly supply pools, while subcontracted units arrive as finished goods. Customer service is managed through shipments, backlog, inventory buffers, fulfillment-window commitments, and certification requirements for selected customer-product streams.

The planning goal is to produce a low-cost operating plan that remains credible for execution: regular production is usually preferable, overtime and subcontracting are available but costly, material procurement should track in-house bills of material, warehouse space is limited, and late deliveries create customer-specific delay compensation. The final quarter should leave the business with the required finished-goods inventory and no unresolved customer backlog.

## Submission Format

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution CSV must use exactly these columns:

```csv
variable,quarter,product,cell,supplier,customer,material,quantity
```

Use the `variable` column to identify the type of planning record:

- `regular_production` and `overtime_production` report units made in a production cell for a product and quarter.
- `setup` reports whether a cell-product campaign is opened in a quarter; use quantity `0` or `1`.
- `procure_material` reports raw material kit procurement by quarter.
- `supplier_use` reports whether a subcontractor is activated in a quarter; use quantity `0` or `1`.
- `subcontract` reports finished product units purchased from a subcontractor.
- `ship` reports units shipped to a customer in a quarter.
- `backlog` reports end-of-quarter unmet demand for a customer and product.
- `inventory` reports end-of-quarter finished-goods inventory by product.

Fill the dimension columns naturally for each row type and leave unused dimensions blank. For example, production rows use `product` and `cell`; subcontract rows use `product` and `supplier`; shipment and backlog rows use `product` and `customer`; material procurement uses `material`; inventory uses `product`. Rows with zero quantities are allowed, and tiny numerical noise is ignored by the evaluator.

## Data Packet

- `config.json`: environment name, planning horizon, solver gap, numerical tolerances, and expected solution columns.
- `quarters.csv`: chronological quarter labels and business season notes.
- `products.csv`: finished assembly products, product families, processing effort, conversion cost, holding and delay cost, terminal inventory targets, warehouse footprint, and horizon-level subcontracting guidance.
- `customers.csv`: customer segment descriptions and default service expectations.
- `demand.csv`: quarterly contract reservations by customer and product.
- `production_cells.csv`: production cell capacity, overtime economics, and fixed operating cost.
- `cell_product_parameters.csv`: product-cell capability, qualification timing, setup cost, campaign size guidance, labor efficiency, and conversion-cost adjustment.
- `quarter_cell_availability.csv`: quarter-specific cell availability adjustments and business notes.
- `product_quarter_overrides.csv`: exceptional campaign caps for specific quarter-cell-product combinations, including equipment-change and audit-window restrictions.
- `materials.csv` and `material_bom.csv`: raw material kit costs and product bills of material.
- `material_supply.csv`: quarterly procurement limits for each material kit.
- `subcontract_suppliers.csv`, `supplier_quarter_capacity.csv`, and `supplier_product_terms.csv`: subcontractor activation costs, quarterly capacity, minimum-use expectations, product eligibility, qualification timing, and finished-goods purchase cost.
- `initial_inventory.csv` and `warehouse_capacity.csv`: starting finished-goods inventory and quarterly warehouse space.
- `service_rules.csv` and `fulfillment_windows.csv`: customer-product service expectations, backlog tolerance, full-horizon fill-rate targets, and same-quarter commitments.
- `customer_certification_rules.csv`, `cell_certification_capacity.csv`, and `supplier_customer_eligibility.csv`: certification and customer eligibility context for selected products, cells, suppliers, and customer streams.

## Operating Intent

Think of this as an integrated production-and-fulfillment plan rather than a simple factory loading exercise. Opening a campaign enables production but brings setup cost and practical batch expectations. Regular and overtime work draw on the same product-cell capabilities but from different labor pools. Internal production consumes material kits; subcontractors provide finished goods and have their own activation and capacity economics. Shipments, backlog, and inventory together describe how demand is served over time.

Some quarters include operational exceptions. Equipment changes, audit windows, supplier qualification timing, certification capacity, and customer-specific eligibility rules are all published as data rather than hidden assumptions. Use those tables to keep the plan operationally plausible while minimizing total cost across production, overtime, materials, setup, subcontracting, supplier activation, inventory holding, and delay compensation.

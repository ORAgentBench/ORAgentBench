# Modular Drive Quarterly Production Plan

A modular-drive manufacturer must plan production, subcontracting, material
purchasing, shipments, backlog, and inventory across the listed quarters. The
company operates multiple assembly cells, serves several customer channels, and
can use qualified subcontract suppliers when internal capacity is tight.

Build a feasible, low-cost plan from the public data files. The plan should
minimize total operating cost, including internal conversion, overtime,
materials, fixed cell operation, setup campaigns, subcontracting, supplier
activation, inventory holding, and customer delay cost.

## Planning Rules

The planning horizon is the sequence of quarters in `data/quarters.csv`.
Product demand is given by quarter, customer, and product. Shipments may occur
in each quarter, and any unmet current demand becomes backlog for that customer
and product until it is shipped later.

Internal assembly is performed on listed production cells. A cell can produce a
product only when that cell-product capability is listed and qualified for the
quarter. Production can use regular hours and overtime hours. Labor hours are
computed from product processing time and the cell-product efficiency factor,
and must fit within the quarter-specific available regular and overtime
capacity for each cell.

Opening a cell-product campaign in a quarter requires a setup decision. If a
campaign is opened, the combined regular and overtime production for that
cell-product-quarter must respect the listed minimum batch and maximum campaign
capacity. Quarter-specific overrides can further reduce a campaign's allowed
production, including to zero.

Internal production consumes materials according to the bill of materials.
Material procurement in each quarter must exactly cover internal production
requirements and may not exceed the quarter's material availability.

Subcontracting is controlled by supplier activation. A supplier used in a
quarter has a fixed activation cost, a total quarterly capacity, and a minimum
volume commitment. Product-specific supplier terms determine which products a
supplier may build, when that qualification starts, the unit cost, and the
quarter-product capacity.

Finished supply from internal production and subcontracting can be shipped to
customers or held as inventory. Inventory carries forward between quarters and
must satisfy the warehouse space capacity in each quarter. Each product also
has a required minimum terminal inventory at the end of the horizon.

Backlog carries forward by customer and product. Quarterly backlog may not
exceed the customer-product backlog fraction in `data/service_rules.csv`.
Across the full horizon, shipments for each customer and product must satisfy
the required fill rate, and final backlog must be zero. If
`data/fulfillment_windows.csv` contains rows, those rows impose additional
minimum same-quarter shipment fractions for the specified demand.

Total subcontracting for a product over the horizon is capped as a share of
that product's total shipped volume. All submitted quantities must be
nonnegative, and setup and supplier-use rows must be binary values.

## Data Files

- `data/config.json`: environment metadata, objective direction, tolerances,
  solver gap target, and required solution columns.
- `data/quarters.csv`: ordered planning quarters and calendar labels.
- `data/products.csv`: product descriptions, processing hours, conversion
  cost, inventory cost, delay penalty, terminal inventory target, warehouse
  space usage, and horizon subcontract-share cap.
- `data/customers.csv`: customer descriptions and delay/service context.
- `data/demand.csv`: demand by quarter, customer, and product.
- `data/production_cells.csv`: cell-level regular hours, overtime hours,
  overtime premium, and fixed operating cost.
- `data/cell_product_parameters.csv`: qualified cell-product campaigns,
  minimum batch size, campaign capacity, setup cost, labor efficiency, and
  conversion-cost multiplier.
- `data/quarter_cell_availability.csv`: quarter-specific regular and overtime
  capacity factors for each cell.
- `data/product_quarter_overrides.csv`: campaign capacity overrides for
  specific quarter-cell-product combinations.
- `data/materials.csv`: material descriptions and unit costs.
- `data/material_bom.csv`: material units required per internally produced
  product unit.
- `data/material_supply.csv`: available material quantities by quarter.
- `data/subcontract_suppliers.csv`: supplier descriptions and fixed activation
  costs.
- `data/supplier_quarter_capacity.csv`: supplier total capacity and minimum
  activation volume by quarter.
- `data/supplier_product_terms.csv`: product eligibility, qualification timing,
  unit cost, and product capacity for each supplier.
- `data/initial_inventory.csv`: beginning finished-goods inventory.
- `data/warehouse_capacity.csv`: warehouse space capacity by quarter.
- `data/service_rules.csv`: backlog and horizon fill-rate commitments by
  customer and product.
- `data/fulfillment_windows.csv`: optional same-quarter fulfillment
  commitments.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, objective or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
variable,quarter,product,cell,supplier,customer,material,quantity
```

Allowed `variable` values are:

- `regular_production`: units made during regular time. Fill `quarter`,
  `product`, and `cell`.
- `overtime_production`: units made during overtime. Fill `quarter`,
  `product`, and `cell`.
- `setup`: binary campaign indicator for a quarter, product, and cell. Fill
  `quarter`, `product`, and `cell`.
- `procure_material`: material purchased in a quarter. Fill `quarter` and
  `material`.
- `supplier_use`: binary supplier activation indicator in a quarter. Fill
  `quarter` and `supplier`.
- `subcontract`: units subcontracted from a supplier for a product in a
  quarter. Fill `quarter`, `product`, and `supplier`.
- `ship`: units shipped to a customer for a product in a quarter. Fill
  `quarter`, `product`, and `customer`.
- `backlog`: ending backlog for a customer and product in a quarter. Fill
  `quarter`, `product`, and `customer`.
- `inventory`: ending inventory for a product in a quarter. Fill `quarter` and
  `product`.

Leave dimensions blank when they are not listed for that variable. Quantities
must be nonnegative numeric values. Omit zero rows or include them with
quantity `0`; the evaluator aggregates rows by their valid dimensions.

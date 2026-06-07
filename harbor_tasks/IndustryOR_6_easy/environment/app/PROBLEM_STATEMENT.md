# Modular Drive Single-Quarter Assembly Plan

A modular-drive manufacturer must prepare one quarter of assembly, purchasing,
subcontracting, shipment, and closing inventory decisions. The company sells a
small set of finished drive products to customer channels and may use both its
own assembly capacity and limited outside assembly support.

Build a feasible, low-cost operating plan from the public data files. The plan
should minimize total conversion, material purchasing, subcontracting, and
finished-goods holding cost while meeting the service commitments implied by
the demand and product tables.

## Planning Rules

Internal production consumes assembly labor and bill-of-material materials. The
total internal labor used across all products must fit within the quarter's
labor capacity, and each product has its own maximum internal production
quantity.

Subcontracted units are available by product up to the product-specific
subcontracting limits. Subcontracted units can be shipped in the same quarter
and count as finished supply, but they do not consume internal labor or
materials.

Shipments are customer-product quantities. They may not exceed the listed
demand for any customer and product. For each product, the combined shipments
to all customers must satisfy at least the product fill-rate target over total
listed demand.

Closing inventory for each product must reconcile beginning inventory, internal
production, subcontracted supply, and total shipments. Closing inventory is
limited by the warehouse space capacity after applying each product's space
usage.

Material procurement must exactly cover the bill-of-material requirement for
internal production. Each material has a unit cost and a maximum available
quantity for the quarter.

## Data Files

- `data/config.json`: environment name, labor capacity, warehouse capacity,
  feasibility tolerance, objective direction, and the required solution
  columns.
- `data/products.csv`: product-level conversion cost, labor requirement,
  holding cost, beginning inventory, production cap, warehouse space usage, and
  fill-rate target.
- `data/customers.csv`: customer identifiers and contextual service-cost
  multipliers.
- `data/demand.csv`: demand by customer and product.
- `data/materials.csv`: material unit costs and available quantities.
- `data/material_bom.csv`: material units required per internally produced
  product unit.
- `data/subcontract_terms.csv`: subcontract unit cost and product-level
  subcontracting capacity.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, objective or cost summary, and
  any validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
variable,product,customer,material,quantity
```

Allowed `variable` values are:

- `production`: internal production for a product. Fill `product`; leave
  `customer` and `material` blank.
- `subcontract`: subcontracted finished units for a product. Fill `product`;
  leave `customer` and `material` blank.
- `ship`: units shipped to a customer for a product. Fill `product` and
  `customer`; leave `material` blank.
- `inventory`: closing inventory for a product. Fill `product`; leave
  `customer` and `material` blank.
- `procure_material`: material purchased for internal production. Fill
  `material`; leave `product` and `customer` blank.

Quantities must be nonnegative numeric values. Omit zero rows or include them
with quantity `0`; the evaluator aggregates rows by their valid dimensions.

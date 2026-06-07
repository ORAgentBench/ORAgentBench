# Agent Brief: Haus Toys Catalog and Production Plan

You are an optimization agent helping Haus Toys choose its 2026 toy catalog and
production plan.

Before writing solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- sets and indices,
- all parameters read from the data files,
- binary catalog launch, family-active, plant setup, and supplier-use variables,
- production, outsourcing, sales, inventory, and backorder variables,
- objective function,
- material, labor, setup, outsourcing, launch, inventory, service, warehouse,
  and family-policy constraints,
- the seed logical rules from `family_policy.csv`.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`. Do not skip directly to a
heuristic, spreadsheet calculation, or non-SCIP/PySCIPOpt solver.

The original hard seed problem asks Haus Toys how many toy trucks, airplanes,
boats, and trains to manufacture with limited wood and steel. It includes three
logical rules: trucks exclude trains, boats require airplanes, and boat quantity
cannot exceed train quantity. This environment expands that product-mix problem
into a 12-month catalog, production, supplier, and fulfillment planning problem.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/months.csv`
- `data/families.csv`
- `data/products.csv`
- `data/materials.csv`
- `data/product_materials.csv`
- `data/material_availability.csv`
- `data/family_policy.csv`
- `data/plants.csv`
- `data/plant_month_availability.csv`
- `data/plant_product_parameters.csv`
- `data/product_resilience_rules.csv`
- `data/outsourcing_suppliers.csv`
- `data/supplier_month_capacity.csv`
- `data/supplier_product_terms.csv`
- `data/channels.csv`
- `data/demand.csv`
- `data/service_rules.csv`
- `data/fulfillment_windows.csv`
- `data/initial_inventory.csv`
- `data/warehouse_capacity.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,product,plant,supplier,channel,family,quantity
family_active,,,,,,AIRPLANE,1
product_launch,,PLANE_GLIDER,,,,,1
plant_setup,2026-01,PLANE_GLIDER,P_WOODSHOP,,,,1
supplier_use,2026-03,,,S_IMPORT,,,1
production,2026-01,PLANE_GLIDER,P_WOODSHOP,,,,1200
outsourcing,2026-03,PLANE_GLIDER,,S_IMPORT,,,400
sales,2026-01,PLANE_GLIDER,,,C_ECOMM,,300
backorder,2026-01,PLANE_GLIDER,,,C_ECOMM,,0
inventory,2026-01,PLANE_GLIDER,,,,,900
```

Rows with zero quantities are allowed. The evaluator ignores tiny numerical
noise. `family_active`, `product_launch`, `plant_setup`, and `supplier_use` rows
are binary and must be reported as `0` or `1` in the `quantity` column.

## Success Criteria

- At least the minimum number of products and families from `config.json` are
  launched.
- Product launches and family-active decisions are consistent.
- The truck/train exclusion, boat-implies-airplane rule, and boat quantity cap
  in `family_policy.csv` are satisfied.
- Production respects plant-product qualification, setup binaries, minimum
  campaign batches, monthly campaign caps, plant setup limits, and monthly
  labor capacity.
- In-house production respects monthly wood, steel, plastic, and electronics
  availability.
- Products with resilience rules must use at least the listed number of
  distinct qualified in-house plants if they are launched.
- Supplier outsourcing respects supplier activation, supplier total capacity,
  minimum-use rules, product qualification, allowed-product rules, and product
  outsourcing share caps.
- Launched products satisfy launch-scaled demand balance, monthly backorder
  caps, horizon fill-rate commitments, special fulfillment windows, and zero
  terminal backorders.
- Finished-goods inventory balances exactly and meets launch-scaled terminal
  inventory targets.
- Warehouse space limits are respected.
- Net profit is as high as possible.

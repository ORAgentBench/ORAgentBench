# Agent Brief: Red Star Container Substitution Plan

You are an optimization agent helping Red Star Plastics Factory create a
nine-month production plan for molded plastic containers.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- sets and indices,
- all parameters read from the data files,
- decision variables, including product setup binaries,
- objective function,
- production, capacity, resin, inventory, fulfillment, substitution, service,
  warehouse, terminal-stock, and contract constraints.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`. Do not skip directly to an ad hoc
heuristic, a spreadsheet calculation, or a non-SCIP/PySCIPOpt solver.

## Business Setting

The seed problem is the Red Star Plastics fixed-charge container problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `12`, the fourth Hard instance. The seed
has six container sizes, a fixed setup cost for activating each container's
dedicated equipment, and the rule that a larger or equal-volume container may
substitute for a smaller demand.

This environment expands that core into a nine-month planning instance with:

- nine container SKUs, including the original six seed sizes and three larger
  logistics containers,
- three plants with product qualifications, labor capacity, resin-family
  capacity, and plant-product monthly campaign caps,
- four sales channels with different exact-fill requirements,
- inventory, warehouse, terminal-stock, and contract exact-fulfillment rules,
- data-backed substitution arcs and per-unit oversizing penalties.

The objective is to minimize total cost while satisfying all demand.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/months.csv`
- `data/products.csv`
- `data/product_setup_rules.csv`
- `data/plants.csv`
- `data/plant_product_parameters.csv`
- `data/plant_month_availability.csv`
- `data/resin_capacity.csv`
- `data/channels.csv`
- `data/demand.csv`
- `data/substitution_rules.csv`
- `data/service_rules.csv`
- `data/initial_inventory.csv`
- `data/warehouse_capacity.csv`
- `data/contract_commitments.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,plant,product,channel,demand_product,supply_product,quantity
regular_production,2026-01,P_REDSTAR_MAIN,CTR_1500_ROUND,,,,1000
overtime_production,2026-01,P_REDSTAR_MAIN,CTR_1500_ROUND,,,,0
setup,2026-01,,CTR_1500_ROUND,,,,1
fulfillment,2026-01,,,C_RETAIL,CTR_1500_ROUND,CTR_1500_ROUND,240
inventory,2026-01,,CTR_1500_ROUND,,,,180
```

Rows with zero quantities are allowed. Tiny numerical noise is ignored.
`setup` rows are binary and must be reported in the same `quantity` column as
`0` or `1`.

## Success Criteria

- Production is allowed only on listed plant-product capability rows and only
  after the plant is qualified for that product.
- Any positive production of a product in a month requires that product's setup
  binary to be active.
- If setup is active, total production of that product over all plants must meet
  the product setup minimum batch.
- Plant-product production respects monthly campaign caps.
- Plant-month regular and overtime labor capacity are respected.
- Plant-month resin-family consumption does not exceed resin availability.
- Every channel-product-month demand is fulfilled exactly.
- Fulfillment uses only allowed same-size or larger-volume substitution arcs.
- Direct exact-size fulfillment meets channel-product minimum fractions.
- Oversized substitution stays under channel-product maximum fractions.
- Product inventory balances exactly from initial inventory through all months.
- Ending inventory meets each product terminal minimum.
- Warehouse capacity is respected every month.
- Contract exact-fulfillment commitments are met.
- Total cost is as low as possible.

Additional manufacturing realism is published in `mold_family_capacity.csv`, `resin_purge_rules.csv`, and `hygiene_campaign_windows.csv`. Mold families limit simultaneous active products and total units, resin-purge rules limit active resin families at selected plants/months, and hygiene windows require audited plant supply for medical, food-service, or industrial commitments.

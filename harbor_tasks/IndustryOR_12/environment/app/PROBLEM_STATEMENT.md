# Red Star Plastics Production Plan

You are helping Red Star Plastics Factory build a nine-month operating plan for molded plastic containers sold to retail, food-service, medical, and industrial channels. The company runs three molding sites, each with different qualifications, labor availability, resin access, mold handling limits, and hygiene/audit obligations.

The planning horizon runs from January through September 2026. The portfolio contains nine container SKUs from small deli cups through export totes. Larger containers can sometimes be supplied in place of smaller requested containers, but these substitutions are costly and commercially limited. The final plan should give the factory a low-cost, executable production and fulfillment schedule that protects customer service, respects plant qualifications, and leaves the required closing stock.

## Planning Context

Red Star makes containers using regular-time and overtime production. Monthly setup decisions determine which product campaigns are active, and active campaigns carry fixed costs and minimum practical run sizes. Plant-product data identifies which SKUs each site can make, when a qualification becomes available, how many units the site can mold in a month, and how that site changes unit cost and labor productivity.

Each site has separate monthly regular labor and overtime labor pools. Production also consumes one resin family per SKU, so plant-month resin availability matters alongside labor. Some months include additional manufacturing controls: mold families may share limited carriers or cooling equipment, resin purge limits may restrict how many resin families can be active at a site, and audited hygiene campaigns require enough production from the named qualified plant to support selected channel commitments.

Demand is given by month, channel, and requested SKU. Every requested unit must be covered in the same month by either the exact SKU or an allowed larger substitute from the substitution table. Channel-specific service rules limit how much substitution is acceptable and require enough exact-SKU fulfillment. Contract commitments add window-level exact-fulfillment obligations for selected channel/product programs, so meeting monthly demand alone is not sufficient.

Inventory carries from month to month by SKU. Initial stock is available before January, ending stock is reported after each month, warehouse capacity is measured using each SKU's space requirement, and September inventory must meet the terminal stock targets in the product table.

The cost tradeoff includes in-house production cost, overtime labor premium, monthly product setup cost, inventory holding cost, and the oversizing/relabeling cost of substitutions. The submitted plan should minimize total operating cost while satisfying the data packet's production, service, inventory, and manufacturing requirements.

## Submission Format

Write the final plan to:

```text
/app/submissions/solution.csv
```

The file must use exactly this header:

```csv
variable,month,plant,product,channel,demand_product,supply_product,quantity
```

Use nonnegative quantities and omit zero-valued rows. Supported variables are:

- `regular_production`: regular-time production for a month, plant, and product. Use `month`, `plant`, and `product`.
- `overtime_production`: overtime production for a month, plant, and product. Use `month`, `plant`, and `product`.
- `setup`: binary product campaign activation for a month. Use `month` and `product`; quantity should be 0 or 1.
- `fulfillment`: demand coverage for a month, channel, requested product, and supplied product. Use `month`, `channel`, `demand_product`, and `supply_product`.
- `inventory`: end-of-month inventory for a product. Use `month` and `product`.

Leave non-applicable fields blank.

Also write the required model, solver, and solve-log artifacts described in `/app/instruction.md`.

## Data Packet

- `config.json`: solver tolerance settings, overtime premium, and required solution columns.
- `months.csv`: planning months, period order, quarter, and seasonal context.
- `products.csv`: SKU descriptions, physical volume, resin family, unit economics, labor and resin usage, storage usage, and September closing-stock targets.
- `product_setup_rules.csv`: fixed campaign activation costs and minimum practical monthly run sizes.
- `plants.csv`: molding sites and business roles.
- `plant_product_parameters.csv`: plant-product qualifications, first available month, monthly production limits, cost multipliers, and labor-efficiency multipliers.
- `plant_month_availability.csv`: monthly regular and overtime labor availability by plant.
- `resin_capacity.csv`: monthly resin availability by plant and resin family.
- `channels.csv`: sales channels and business priority context.
- `demand.csv`: monthly demand by channel and requested SKU.
- `substitution_rules.csv`: permitted requested/supplied SKU pairings and per-unit substitution costs.
- `service_rules.csv`: channel/SKU direct-fill and substitution tolerance requirements.
- `initial_inventory.csv`: inventory available before January.
- `warehouse_capacity.csv`: monthly total warehouse-space capacity.
- `contract_commitments.csv`: exact-SKU fulfillment commitments over named contract windows.
- `mold_family_capacity.csv`: month/site mold-family controls for active products and total units.
- `resin_purge_rules.csv`: month/site limits on active resin families.
- `hygiene_campaign_windows.csv`: month/site/channel audit campaigns that require qualifying plant supply for listed SKUs.

## Operating Intent

A good plan ties production, fulfillment, and inventory together. Production should occur only at qualified plants and in months where the product campaign is active. Regular-time production and overtime production draw from separate labor pools, while both consume resin and plant-product capacity. Setup decisions should be used deliberately: activating a product campaign incurs the listed cost and represents a meaningful production run, not a symbolic switch.

Fulfillment should cover every monthly channel/SKU demand line using only permitted supply SKUs. Direct fulfillment is commercially preferred and sometimes contractually required, while larger substitutes are available only within the service limits and with the published substitution cost. Exact-SKU contract windows must be honored using direct fulfillment of the requested product.

Inventory should reconcile naturally from starting stock, monthly production, demand coverage, and ending stock. Warehouse space is limited each month, and the September close must leave the product-level reserve required for the next operating cycle.

The additional manufacturing tables are part of the public operating packet. Mold-family rows describe site/month situations where only a limited mix or volume of related products can be handled. Resin-purge rows describe site/month cleanup restrictions on mixing resin families. Hygiene campaign rows identify audited programs where the named plant must produce enough of the listed SKUs to support the relevant channel demand. Treat these rows as binding operating requirements, not advisory notes.

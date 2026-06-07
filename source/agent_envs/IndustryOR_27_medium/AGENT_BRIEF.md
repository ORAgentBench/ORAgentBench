# Agent Brief: Meridian Components Two-Stage Factory Plan

You are an optimization agent helping Meridian Components build a six-month
production and shipment plan for a small discrete-parts factory.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- months, products, customer channels, production stages, and machines,
- all parameters read from the data files,
- production-allocation decisions by month, stage, machine, and product,
- shipment decisions by month, product, and channel,
- product setup decisions by month and product,
- objective and constraints for two-stage balance, sparse machine eligibility,
  regular/overtime capacity, setup minimums and campaign caps, material
  availability, demand limits, service rules, cumulative contract commitments,
  product-family campaign limits, cleaning conflicts, finished-goods inventory
  carryover, quality-release lag and route yields, machine setup-hour loads,
  campaign starts/continuations, setup-crew capacity, material reserves, and
  channel-mix windows.

The intended efficient model uses aggregate production allocation variables for
eligible machine-product-stage combinations. Avoid a part-by-part or
order-by-order formulation; it will be much weaker than the natural aggregate
model for this task.

After the model is written, implement and solve it with `PySCIPOpt` inside the
task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the two-stage factory product-mix problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `27`, the eighth Hard instance. The seed
has products that require both process A and process B, machines with product
eligibility restrictions, machine-hour capacities, raw material costs, sale
prices, and a profit-maximization objective.

This environment keeps that core and expands it into a realistic six-month
production plan with:

- five products, including the three seed product families,
- two A-stage machines and three B-stage machines,
- sparse process eligibility and product-machine processing rates,
- monthly regular capacity plus limited overtime,
- material availability by month,
- customer-channel demand and service commitments,
- setup costs, minimum campaign sizes, and campaign caps,
- machine setup hours that consume capacity when a product campaign is active,
- finished-goods inventory carryover with holding cost and final safety-stock
  requirements,
- route-specific good yield and quality-release lag before completed units can
  enter shippable inventory,
- campaign restart and continuation rules with shared setup-crew capacity,
- family-level campaign limits,
- cleaning conflicts between specific products in the same month,
- channel-mix windows for selected customer/product commitments,
- material reserve rules that keep limited stock unused for rework or
  validation,
- contextual quality and maintenance tables that explain the business setting.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/months.csv`
- `data/products.csv`
- `data/channels.csv`
- `data/machines.csv`
- `data/process_routes.csv`
- `data/machine_month_capacity.csv`
- `data/materials.csv`
- `data/material_bom.csv`
- `data/material_availability.csv`
- `data/demand.csv`
- `data/channel_service_rules.csv`
- `data/setup_rules.csv`
- `data/machine_setup_hours.csv`
- `data/finished_goods_inventory_policy.csv`
- `data/quality_release_rules.csv`
- `data/route_yield_rates.csv`
- `data/campaign_transition_rules.csv`
- `data/setup_crew_capacity.csv`
- `data/channel_mix_windows.csv`
- `data/material_reserve_rules.csv`
- `data/family_campaign_limits.csv`
- `data/contract_commitments.csv`
- `data/product_conflict_rules.csv`
- `data/quality_context.csv`
- `data/maintenance_notes.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,month,stage,machine,product,channel,quantity
production,2026-01,A,A1,CORE_I,,120
production,2026-01,B,B1,CORE_I,,120
shipment,2026-01,,,CORE_I,STANDARD,120
setup,2026-01,,,CORE_I,,1
```

Production and shipment quantities are finished units. `setup` rows are binary
and must use `0` or `1` in the same `quantity` column. Rows with zero quantities
are allowed, but are not required.

## Success Criteria

- Every month, stage, machine, product, and channel must appear in the data.
- Production may use only listed eligible process-route rows.
- Each gross completed product unit must receive exactly one unit of A
  processing and one unit of B processing in the same month.
- Shipments may draw only from released good inventory. Gross B-stage
  completion becomes released good inventory after applying route-specific good
  yields and product quality-release lags.
- Shipments may not exceed channel demand and must meet channel service rules.
- Selected channel-mix windows must meet their cumulative share bounds.
- Cumulative contract commitments must be met.
- Machine-month processing hours must stay within regular plus overtime
  capacity, including setup-hour loads for active product campaigns.
- Overtime hours are allowed only up to the listed monthly limit and are costed
  in the objective.
- Material consumption from completed production must not exceed monthly
  availability after preserving required reserves.
- Unreleased good units in the quality pipeline must respect product caps.
- Finished-goods inventory must remain nonnegative, respect maximum storage
  limits, incur holding cost, and meet final safety-stock targets.
- Positive completed product output requires setup.
- Setup campaign starts, continuations, minimum run windows, restart penalties,
  and setup-crew capacity must be respected.
- Active setup must meet minimum campaign size and may not exceed campaign cap.
- Product-family monthly setup limits must be respected.
- Cleaning conflict rules must be respected.
- The submitted plan should maximize total profit.

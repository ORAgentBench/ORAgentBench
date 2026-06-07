# Agent Brief: EV Battery Recycling Network

You are an optimization agent helping a regional battery stewardship program
plan its reverse-logistics network for retired EV battery packs.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- source markets and two battery chemistries,
- candidate collection hubs and diagnostic testing centers,
- downstream remanufacturing, second-life, recycling, and disposal outlets,
- facility opening decisions,
- source-market-preserving flows across all three network stages,
- lane and facility capacity rules,
- flow conservation through hubs and testing centers,
- NMC certification and remanufacturing/audit eligibility,
- damaged-pack high-value recovery limits,
- chemistry-specific policy shares,
- a carbon cap, and
- the total net-cost objective.

Use `PySCIPOpt` in the task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The scenario is adapted from recent work on sustainable reverse logistics
network design for waste electric-vehicle batteries. The public instance is
self-contained and uses synthetic regional data rather than the paper's
numerical data.

This medium environment emphasizes network-flow modeling with realistic
reverse-logistics details:

- 11 take-back markets,
- 2 battery chemistries,
- 6 candidate collection hubs,
- 5 candidate diagnostic testing centers,
- 8 downstream outlets,
- 100 directed candidate lanes,
- facility opening and minimum-utilization rules,
- chemistry and hazardous-routing eligibility,
- source-market traceability carried through transshipment,
- damaged-pack limits on high-value recovery,
- hydrometallurgical and pyrometallurgical recycling-share rules,
- hard carbon-budget accounting.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/markets.csv`
- `data/collection_hubs.csv`
- `data/testing_centers.csv`
- `data/outlets.csv`
- `data/policy_rules.csv`
- `data/lanes.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
record_type,stage,origin_id,destination_id,market_id,chemistry,quantity
open,collection_hub,C01,,,,1
open,testing_center,T01,,,,1
flow,market_to_hub,M01,C01,M01,lfp,84.25
```

## Success Criteria

- All retired packs are routed through the three network layers.
- Every submitted lane, chemistry, market, hub, test center, and outlet is
  valid.
- Opened facilities obey maximum capacity and minimum throughput.
- Closed facilities carry no flow.
- Source-market and chemistry labels remain consistent through every layer.
- Safety, audit, damaged-pack, recycling-share, disposal, lane-capacity, and
  carbon-budget rules are satisfied.
- The total net cost should be as low as possible.

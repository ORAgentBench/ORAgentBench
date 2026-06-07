# EV Battery Recycling Reverse Logistics Network

A regional battery stewardship program must route retired electric-vehicle
battery packs from dealer take-back markets through authorized collection hubs,
testing centers, and downstream recovery outlets. The program wants a low-cost
plan that handles every retired pack while staying inside its carbon budget and
respecting safety, traceability, and recycling-policy commitments.

The planning objective is to minimize total net system cost. Net cost includes
facility opening costs, transportation costs, collection handling costs,
diagnostic testing costs, downstream processing costs, carbon charges, and
credits for recovered value from remanufacturing, second-life use, and material
recovery.

## Public Data

- `config.json` gives the planning settings, carbon price, carbon cap, and
  feasibility tolerance.
- `markets.csv` lists retired LFP and NMC battery volumes by take-back market,
  damaged-pack shares, traceability scores, and any minimum audited-testing
  share for that market.
- `collection_hubs.csv` lists candidate collection hubs, fixed costs,
  capacities, minimum throughputs, handling costs, handling emissions, and NMC
  certification.
- `testing_centers.csv` lists candidate diagnostic centers, fixed costs,
  capacities, minimum throughputs, test costs, emissions, audit-upgrade status,
  and remanufacturing certification.
- `outlets.csv` lists downstream remanufacturing, second-life, recycling, and
  secure-disposal outlets, including capacities, chemistry eligibility,
  processing costs, recovered values, and processing emissions.
- `policy_rules.csv` gives chemistry-specific recovery and disposal rules.
- `lanes.csv` lists allowed directed lanes between adjacent network layers,
  including mode, distance, capacity, per-kilometer cost, emissions, and
  chemistry eligibility.

## Required Output

Create `submissions/solution.csv` with the exact schema:

```csv
record_type,stage,origin_id,destination_id,market_id,chemistry,quantity
open,collection_hub,C01,,,,1
open,testing_center,T01,,,,1
flow,market_to_hub,M01,C01,M01,lfp,84.25
flow,hub_to_test,C01,T01,M01,lfp,84.25
flow,test_to_outlet,T01,H01,M01,lfp,84.25
```

Use `record_type = open` for opened collection hubs and testing centers. For
open rows, put the facility identifier in `origin_id`, use stage
`collection_hub` or `testing_center`, leave `destination_id`, `market_id`, and
`chemistry` blank, and put `1` in `quantity`.

Use `record_type = flow` for routed battery packs. Flow rows must use one of
the three lane stages: `market_to_hub`, `hub_to_test`, or `test_to_outlet`.
Each flow row must keep the source `market_id` and battery `chemistry`
(`lfp` or `nmc`) so the evaluator can verify traceability rules after
transshipment.

## Feasibility Rules

- Every retired LFP and NMC pack in `markets.csv` must be routed from its
  market through exactly one collection-hub layer, one testing-center layer,
  and one downstream outlet layer.
- Flow may only use lanes listed in `lanes.csv`, and only when the lane permits
  the relevant chemistry.
- Flow conservation must hold for every source market, chemistry, collection
  hub, and testing center.
- A collection hub or testing center may carry flow only if it is opened.
- Opened collection hubs and testing centers must respect both maximum capacity
  and minimum throughput.
- Collection hubs not certified for NMC may not handle NMC packs.
- Testing centers not certified for remanufacturing may not send packs to
  remanufacturing.
- Markets with low traceability may send packs to remanufacturing only through
  an audit-upgrade testing center.
- Each market's audited-testing share must meet the requirement published in
  `markets.csv`.
- Damaged-pack shares limit how much of each market and chemistry may go to
  high-value channels, meaning remanufacturing or second-life outlets.
- Each downstream outlet must respect its total capacity and chemistry
  eligibility.
- Lane capacities apply to the total flow on each directed lane across both
  chemistries and all source markets.
- Chemistry-specific policy rules must be met: high-value recovery floor,
  second-life floor, recycling floor, disposal ceiling, hydrometallurgical
  share of recycling, and pyrometallurgical share of recycling.
- Total carbon emissions from facilities, transportation, handling, testing,
  and downstream processing must not exceed the carbon cap in `config.json`.

The evaluator recomputes feasibility and objective value from the public data
and the submitted plan.

# Agent Brief: BlueRiver Export Container Loading Plan

You are an optimization agent helping BlueRiver Appliances prepare a container
loading plan for an export sailing.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- candidate containers, shipment waves, destination lanes, and SKU families,
- all parameters read from the data files,
- integer SKU allocation decisions by container,
- binary container-use and SKU-presence decisions,
- binary loading-slot assignment decisions for used containers,
- objective and constraints for shipping every required unit, container weight
  and pallet limits, minimum loaded weight, route and equipment compatibility,
  per-container companion goods, minimum dunnage cartons, product co-loading
  conflicts, wave commitments, lane commitments, family weight-share rules,
  SKU split/stacking limits, customs-window throughput, and lane-document
  sample rules, plus loading-bay slot eligibility, wave deadlines, bay resource
  capacity, reefer plug availability, dangerous-goods escort capacity, and
  slot handling charges.

The intended efficient model is a bin-packing plus loading-schedule MIP with
aggregate integer quantities by container and SKU. Avoid a carton-by-carton
formulation.

After the model is written, implement and solve it with `PySCIPOpt` inside the
task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the container-packing problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `34`, the ninth Hard instance. The seed
minimizes the number of containers while respecting maximum and minimum load
weights, fixed SKU demands, an A-with-C companion rule, and a minimum amount of
D in every used container.

This environment keeps that core and expands it into a realistic export loading
problem with:

- eight SKUs derived from the seed cargo families,
- ten available containers across two shipment waves and three destination
  lanes,
- dry, reefer, and dangerous-goods approved equipment,
- security seal, liner, and customs-window restrictions,
- cold-chain and dangerous-goods compatibility rules,
- per-container A/C companion requirements and D dunnage minimums,
- destination-lane and early-wave service commitments,
- pairwise co-loading conflicts and heavy-family weight-share limits,
- SKU split requirements and per-container stack-height limits,
- customs-window throughput caps by gate appointment,
- lane-level documentation-sample rules for audited customs files,
- loading-bay slots with forklift, inspection, reefer-plug, dangerous-goods
  escort, slot weight, and wave-deadline restrictions,
- contextual appointment and customs tables that explain operational noise but
  do not replace the listed rules.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/containers.csv`
- `data/skus.csv`
- `data/sku_container_overrides.csv`
- `data/companion_rules.csv`
- `data/container_minimum_skus.csv`
- `data/pair_conflicts.csv`
- `data/wave_commitments.csv`
- `data/lane_commitments.csv`
- `data/lane_sku_balance.csv`
- `data/family_weight_share_rules.csv`
- `data/sku_split_rules.csv`
- `data/customs_window_capacity.csv`
- `data/lane_document_rules.csv`
- `data/loading_slots.csv`
- `data/container_handling_requirements.csv`
- `data/bay_resource_capacity.csv`
- `data/wave_loading_deadlines.csv`
- `data/container_type_policy.csv`
- `data/appointment_calendar.csv`
- `data/customs_notes.csv`
- `data/quality_context.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,container_id,sku_id,slot_id,quantity
load,C01,A_EXPORT_KIT,,12
use,C01,,,1
schedule,C01,,AM1_B1,1
```

`load` rows are integer unit counts. `use` rows are binary and must use `0` or
`1` in the same `quantity` column. `schedule` rows assign each used container
to exactly one loading slot and are also binary. Rows with zero quantities are
allowed, but are not required.

## Success Criteria

- Every container and SKU must appear in the data.
- All required SKU units must be loaded exactly once.
- A loaded SKU may only use compatible containers.
- A used container must satisfy maximum weight, minimum weight, and pallet
  capacity.
- Every used container must carry the required dunnage cartons.
- In each used container, A-family export kits must be accompanied by the
  required C-family cushion inserts.
- Co-loading conflicts must be respected.
- Wave and lane service commitments must be met.
- Lane-specific SKU balance rules must be met for audited or first-wave cargo.
- Family weight-share limits must be respected.
- SKU split rules and per-container maxima must be respected.
- Customs-window container-count and weight throughput limits must be respected.
- Lane documentation-sample requirements must be met.
- Every used container must be assigned to one eligible loading slot.
- Loading slots and bay periods must respect slot capacity, wave deadlines,
  forklift hours, inspection hours, reefer plug slots, dangerous-goods escort
  availability, and slot/period weight limits.
- The submitted plan should minimize total logistics cost while using as few
  containers as the cost structure makes economical.

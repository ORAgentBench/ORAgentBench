# Problem Statement

You are an optimization agent helping BlueRiver Appliances prepare a container
loading plan for an export sailing.

## Industrial Context

BlueRiver Appliances is preparing export orders for shipment using a limited
set of available containers. Each container has a specific equipment type,
departure wave, destination lane, capacity profile, customs window, and loading
requirements.

The shipment includes SKUs with different weights, pallet footprints, handling
costs, temperature needs, dangerous-goods status, liner requirements, security
requirements, and commercial commitments. Some cargo must travel in chilled
equipment, some must use dangerous-goods-approved containers, some must be
loaded with liner protection, and some must meet higher seal or security levels.

The plan must decide how to load all required units into containers, while also
scheduling every used container into a feasible outbound loading slot. The final
plan must be executable at the dock, respecting container compatibility, cargo
co-loading rules, wave and lane commitments, customs-window capacity, loading
bay availability, crew resources, reefer plug availability, and dangerous-goods
supervision.

The objective is to produce a low-cost loading plan that uses the container pool
efficiently and satisfies all operational and commercial requirements.

## Planning Decisions

For each candidate container and SKU, decide how many units of that SKU are
loaded into the container.

For each candidate container, decide whether the container is used.

For each used container, choose exactly one loading slot.

The objective is to minimize total loading cost, including:

- fixed cost for used containers,
- SKU handling cost for loaded units,
- loading-slot handling charges.

## Data Dictionary

`data/config.json`

- Solver settings, evaluator tolerances, and the required solution schema.

`data/containers.csv`

- Candidate containers, including equipment type, departure wave, destination
  lane, weight limits, pallet capacity, fixed cost, security tier, liner status,
  dangerous-goods approval, reefer capability, customs window, and operating
  context.

`data/skus.csv`

- Cargo SKUs, including required units, unit weight, pallet footprint, handling
  cost, temperature class, dangerous-goods status, liner requirement, minimum
  security tier, SKU family, and business context.

`data/sku_container_overrides.csv`

- Explicit compatibility overrides for specific SKU-container pairs. These rules
  may allow or forbid a pairing beyond the general compatibility rules.

`data/companion_rules.csv`

- Per-container co-loading requirements. Certain SKUs trigger a requirement for
  companion SKUs to travel in the same container at the specified ratio.

`data/container_minimum_skus.csv`

- Minimum required SKU quantities that must appear in used containers, either
  for all equipment types or for selected container types.

`data/pair_conflicts.csv`

- SKU pairs that cannot be loaded together in the same container.

`data/wave_commitments.csv`

- Minimum and optional maximum quantities that must be loaded on specified
  departure waves.

`data/lane_commitments.csv`

- Minimum and optional maximum quantities that must be loaded to specified
  destination lanes.

`data/family_weight_share_rules.csv`

- Limits on how much of a used container's loaded weight may come from selected
  SKU families.

`data/sku_split_rules.csv`

- SKU-level split requirements, including maximum units per container and
  minimum number of distinct containers that must carry the SKU.

`data/customs_window_capacity.csv`

- Capacity limits for customs or documentation windows, including limits on the
  number of used containers and total loaded cargo weight.

`data/lane_document_rules.csv`

- Lane-level documentation or sample-carton requirements tied to audited cargo.

`data/loading_slots.csv`

- Available loading bay-time slots, including period, bay, sequence, customs
  window, accepted container types, dangerous-goods capability, reefer plug
  availability, loaded-weight limit, and slot cost.

`data/container_handling_requirements.csv`

- Resource requirements for each scheduled container type, including forklift
  hours, inspection hours, dangerous-goods escort units, and reefer plug use.

`data/bay_resource_capacity.csv`

- Shared loading-period capacity, including container throughput, forklift
  hours, inspection hours, dangerous-goods escort capacity, reefer plug slots,
  and loaded-weight capacity.

`data/wave_loading_deadlines.csv`

- Latest allowed loading-slot sequence for each departure wave.

`data/container_type_policy.csv`, `data/appointment_calendar.csv`,
`data/customs_notes.csv`, and `data/quality_context.csv`

- Contextual information that helps explain the operating environment. Binding
  numerical requirements are provided in the rule tables listed above.

## Operational Rules

All required SKU units must be loaded exactly once. Loading quantities are
integer unit counts.

A SKU may be loaded into a container only when the pairing is compatible. General
compatibility follows the SKU and container attributes: chilled cargo requires
reefer equipment, dangerous-goods cargo requires dangerous-goods approval,
liner-required cargo must use a container with a liner, and the container must
meet the SKU's minimum security tier. Explicit compatibility overrides may
further allow or forbid individual SKU-container pairings.

A used container must satisfy its minimum and maximum loaded-weight limits. It
must also stay within its pallet-position capacity.

Certain SKUs must appear in every used container, or in every used container of
a specified type, according to the minimum-SKU rules.

Some SKUs require companion cargo in the same container. When a trigger SKU is
loaded, the required companion SKU quantity must also be loaded in that container
at the required ratio.

SKU pairs listed as conflicts may not be loaded together in the same container.

Wave commitments and lane commitments must be satisfied by aggregating the
quantities loaded into containers assigned to the relevant departure wave or
destination lane.

Family weight-share rules limit how much of a container's loaded weight may come
from specified SKU families.

SKU split rules may limit the number of units of a SKU in any single container
and may require that the SKU be distributed across multiple containers.

Customs-window capacity rules limit both the number of used containers and the
total loaded cargo weight processed in each appointment or documentation window.

Lane documentation rules require enough documentation or sample cartons to travel
on the same destination lane as the audited cargo they support.

Every used container must be assigned to exactly one loading slot. The selected
slot must match the container's customs window, accept the container's equipment
type, satisfy the departure-wave loading deadline, and provide any required
dangerous-goods or reefer capability.

At most one used container may occupy a loading slot.

For each loading period, scheduled containers consume shared dock resources such
as forklift hours, inspection hours, dangerous-goods escort units, reefer plug
slots, and loaded-weight handling capacity. These period-level resource limits
must not be exceeded.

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

`load` rows are integer unit counts. `schedule` rows assign each used container
to exactly one loading slot. Rows with zero quantities are
allowed, but are not required.

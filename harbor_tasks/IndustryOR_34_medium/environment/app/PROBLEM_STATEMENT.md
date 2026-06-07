# Problem Statement

You are an optimization agent helping BlueRiver Appliances prepare a container
loading plan for an export sailing.

## Industrial Context

BlueRiver Appliances is preparing export orders for shipment using a limited
pool of candidate containers. Each container has its own equipment type,
departure wave, destination lane, customs window, loading capacity, security
level, and dock-handling requirements.

The shipment contains multiple SKUs with different weights, pallet footprints,
handling costs, temperature requirements, dangerous-goods status, moisture-liner
needs, security requirements, and commercial delivery commitments. Some cargo
requires reefer equipment, some may travel only in dangerous-goods-approved
containers, some requires liner protection, and some must meet higher seal or
security standards.

The loading plan must decide how all required SKU units are assigned to
containers and how each used container is scheduled at the outbound dock. The
plan must be physically packable, commercially compliant, and executable during
the available loading slots.

Operational feasibility includes container-SKU compatibility, container weight
and pallet limits, co-loading requirements, cargo conflicts, departure-wave and
destination-lane commitments, lane-level SKU balance rules, customs-window
capacity, SKU loading-sequence rules, documentation requirements, bay-slot
eligibility, dock resource limits, reefer plug availability, and
dangerous-goods supervision.

The goal is to create a low-cost export loading plan that uses the container
pool efficiently while satisfying all cargo, customs, lane, and dock execution
requirements.

## Planning Decisions

For each candidate container and SKU, decide how many units of that SKU are
loaded into the container.

For each candidate container, decide whether the container is used.

For each used container, assign exactly one loading slot.

The objective is to minimize total loading cost, including:

- fixed cost for used containers,
- SKU handling cost for loaded units,
- loading-slot handling charges.

Because container fixed costs are substantial, avoiding unnecessary container
usage remains an important part of the plan.

## Data Dictionary

`data/config.json`

- Solver settings, evaluator tolerances, and the required solution schema.

`data/containers.csv`

- Candidate container information, including equipment type, departure wave,
  destination lane, weight limits, pallet capacity, fixed cost, security tier,
  liner status, dangerous-goods approval, reefer capability, customs window, and
  operating context.

`data/skus.csv`

- SKU information, including required units, unit weight, pallet footprint,
  handling cost, temperature class, dangerous-goods status, liner requirement,
  minimum security tier, SKU family, and business context.

`data/sku_container_overrides.csv`

- Explicit compatibility overrides for individual SKU-container pairs. These
  rules may allow or forbid a pairing beyond the general compatibility rules.

`data/companion_rules.csv`

- Per-container co-loading requirements. Certain SKUs trigger requirements for
  companion SKUs to travel in the same container at a specified ratio.

`data/container_minimum_skus.csv`

- Minimum required SKU quantities that must appear in used containers, either
  for all container types or for selected container types.

`data/pair_conflicts.csv`

- SKU pairs that cannot be loaded together in the same container.

`data/wave_commitments.csv`

- Minimum and optional maximum quantities that must be loaded on specified
  departure waves.

`data/lane_commitments.csv`

- Minimum and optional maximum quantities that must be loaded to specified
  destination lanes.

`data/lane_sku_balance.csv`

- Lane-specific SKU quantity requirements, including minimum or maximum units of
  selected audited, kitting, or documentation cargo on a destination lane.

`data/family_weight_share_rules.csv`

- Limits on how much of a used container's loaded weight may come from selected
  SKU families.

`data/sku_split_rules.csv`

- SKU split requirements, including maximum units per container and minimum
  number of distinct containers that must carry a controlled SKU.

`data/customs_window_capacity.csv`

- Customs-window or documentation-window capacity limits, including limits on
  used container count and total loaded cargo weight.

`data/lane_document_rules.csv`

- Lane-level documentation or sample-carton requirements tied to audited cargo
  loaded on the same destination lane.

`data/loading_slots.csv`

- Available loading bay-time slots, including loading period, bay, sequence,
  customs window, accepted container types, dangerous-goods capability, reefer
  plug availability, loaded-weight limit, and slot cost.

`data/container_handling_requirements.csv`

- Resource requirements for scheduled containers by equipment type, including
  forklift hours, inspection hours, dangerous-goods escort units, and reefer
  plug use.

`data/bay_resource_capacity.csv`

- Shared loading-period capacity, including scheduled container throughput,
  forklift hours, inspection hours, dangerous-goods escort capacity, reefer plug
  slots, and loaded-weight handling capacity.

`data/wave_loading_deadlines.csv`

- Latest allowed loading-slot sequence for each departure wave.

`data/sku_sequence_rules.csv`

- SKU-level loading-sequence requirements. These may restrict the earliest or
  latest loading-slot sequence for a SKU, or impose a weighted-average latest
  loading sequence based on where its units are loaded.

`data/container_type_policy.csv`, `data/appointment_calendar.csv`,
`data/customs_notes.csv`, and `data/quality_context.csv`

- Contextual operating information. Binding numerical requirements are provided
  by the rule tables listed above.

## Operational Rules

All required SKU units must be loaded exactly once. Loading quantities are
integer unit counts.

A SKU may be loaded into a container only when the pairing is compatible. General
compatibility follows the SKU and container attributes: chilled cargo requires
reefer equipment, dangerous-goods cargo requires dangerous-goods approval,
liner-required cargo must use a container with a liner, and the container must
meet the SKU's minimum security tier. Explicit compatibility overrides may
further allow or forbid specific SKU-container pairings.

SKU-specific loading-sequence rules must be satisfied using the loading slot
chosen for each container carrying that SKU. If a SKU has minimum or maximum
slot-sequence restrictions, its loaded units must be assigned to containers
scheduled within the allowed sequence range. If a SKU has a weighted-average
latest sequence rule, the average loading sequence of its units must remain
within the required limit.

A used container must satisfy its minimum and maximum loaded-weight limits. It
must also stay within its pallet-position capacity.

Certain SKUs must appear in every used container, or in every used container of
a specified type, according to the minimum-SKU rules.

Some SKUs require companion cargo in the same container. When a trigger SKU is
loaded, the required companion SKU quantity must also be loaded in that
container at the required ratio.

SKU pairs listed as conflicts may not be loaded together in the same container.

Wave commitments and lane commitments must be satisfied by aggregating the
quantities loaded into containers assigned to the relevant departure wave or
destination lane.

Lane-SKU balance rules must also be satisfied for the listed lane and SKU
combinations. These rules may require minimum quantities or impose maximum
quantities for selected cargo on a lane.

Family weight-share rules limit how much of a container's loaded weight may come
from specified SKU families.

SKU split rules may limit the number of units of a SKU in any single container
and may require that the SKU be spread across multiple containers.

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


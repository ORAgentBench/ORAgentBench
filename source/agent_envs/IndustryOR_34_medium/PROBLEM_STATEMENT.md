# Problem Statement

## Industrial Context

BlueRiver Appliances is loading a set of export orders into a finite pool of
containers. The original seed problem asks for the fewest containers needed to
pack five cargo families under capacity limits, minimum load rules, and simple
co-loading requirements. This task keeps that packing core but reflects a more
realistic port operation: some containers have reefer units, some are approved
for dangerous goods, some have liner kits and higher-security seals, and
commercial teams require certain quantities to depart in an early wave or reach
specific destination lanes.
The harder operating packet also includes physical stack-height split rules,
gate-window throughput limits, and customs documentation samples that must
travel on the same lane as audited cargo. The final loading plan must also be
executable at the outbound dock: each used container needs a loading-bay slot
with the right customs window, bay capabilities, crew resources, reefer plug
availability, and dangerous-goods supervision.

## Planning Decisions

For each candidate container and SKU, decide how many units to load. For each
container, decide whether it is used. For each used container, choose one
loading slot.

The objective is to minimize:

```text
fixed cost of used containers
+ SKU handling cost for loaded units
+ loading-slot handling charge
```

Fixed container costs are intentionally large enough that reducing unnecessary
container usage remains the dominant packing objective, consistent with the
seed problem.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `integrality_tolerance`, `binary_tolerance`:
  evaluator tolerances.
- `solution_columns`: exact required solution schema.

`data/containers.csv`

- `container_id`: candidate container key.
- `container_type`: dry, reefer, or dangerous-goods dry equipment.
- `wave`: departure wave.
- `lane`: destination lane.
- `max_weight_tons`: maximum allowed cargo weight.
- `min_weight_tons`: minimum loaded cargo weight if the container is used.
- `pallet_capacity`: maximum pallet-position equivalent.
- `fixed_cost`: cost if the container is used.
- `security_tier`: seal/security level.
- `has_liner`: whether a moisture liner kit is installed.
- `hazmat_approved`: whether the container may carry regulated dangerous goods.
- `reefer`: whether the container has active cold-chain capability.
- `customs_window`: appointment or documentation window.
- `business_note`: context.

`data/skus.csv`

- `sku_id`: SKU key.
- `seed_label`: seed cargo family lineage.
- `sku_family`: family used for weight-share rules.
- `required_units`: units that must be loaded.
- `unit_weight_tons`: tons per unit.
- `pallet_positions`: pallet-position equivalent per unit.
- `handling_cost_per_unit`: loading and documentation handling cost.
- `temperature_class`: ambient or chilled.
- `hazmat`: whether the SKU is regulated dangerous goods.
- `requires_liner`: whether moisture liner equipment is mandatory.
- `min_security_tier`: minimum seal/security level.
- `business_note`: context.

`data/sku_container_overrides.csv`

- `sku_id`, `container_id`: explicit compatibility override key.
- `allowed`: `1` allows, `0` forbids.
- `reason`: business reason.

These overrides sit on top of the general temperature, dangerous-goods, liner,
and security rules.

`data/companion_rules.csv`

- `trigger_sku`: SKU that creates the requirement.
- `companion_sku`: SKU that must accompany it in the same container.
- `min_companion_per_trigger`: minimum companion units per trigger unit.
- `scope`: currently `per_container`.
- `business_note`: context.

`data/container_minimum_skus.csv`

- `sku_id`: SKU that must appear in used containers.
- `min_units_per_used_container`: minimum units required in each used
  container.
- `applies_to_container_type`: `ALL` or a specific container type.
- `business_note`: context.

`data/pair_conflicts.csv`

- `sku_id`, `conflict_sku_id`: pair that cannot share a container.
- `business_note`: context.

`data/wave_commitments.csv`

- `sku_id`, `wave`: commitment key.
- `min_units`: minimum units that must be loaded on that wave.
- `max_units`: maximum units that may be loaded on that wave. Blank means no
  upper cap.
- `business_note`: context.

`data/lane_commitments.csv`

- `sku_id`, `lane`: destination-lane commitment key.
- `min_units`: minimum units that must be loaded to that lane.
- `max_units`: maximum units that may be loaded to that lane. Blank means no
  upper cap.
- `business_note`: context.

`data/lane_sku_balance.csv`

- `lane`, `sku_id`: lane-SKU rule key.
- `min_units`: minimum units of that SKU required on the lane. Blank means no
  minimum.
- `max_units`: maximum units of that SKU allowed on the lane. Blank means no
  maximum.
- `reason`: operational explanation.

`data/family_weight_share_rules.csv`

- `sku_family`: family controlled by the rule.
- `max_weight_share`: maximum fraction of a used container's loaded weight that
  may come from the family.
- `applies_to_container_type`: `ALL` or a specific container type.
- `business_note`: context.

`data/sku_split_rules.csv`

- `sku_id`: SKU controlled by the rule.
- `max_units_per_container`: maximum units of the SKU in any one container.
- `min_distinct_containers`: minimum number of distinct containers that must
  carry the SKU.

`data/customs_window_capacity.csv`

- `customs_window`: appointment or documentation window.
- `max_used_containers`: maximum used containers assigned to the window.
- `max_weight_tons`: maximum loaded cargo weight processed in the window.

`data/lane_document_rules.csv`

- `lane`: destination lane.
- `controlled_sku`: audited cargo SKU.
- `document_sku`: sample/documentation SKU that must accompany the lane.
- `min_document_units_per_control_unit`: minimum lane-level document-sample
  ratio.

`data/loading_slots.csv`

- `slot_id`: loading bay-time key.
- `period_id`: shared resource period.
- `bay_id`: physical loading bay.
- `sequence`: order of the slot within the sailing day.
- `customs_window`: appointment or documentation window served by the slot.
- `allowed_container_types`: container types accepted at the bay, separated by
  `|` when multiple types are allowed.
- `allows_dg`: whether dangerous-goods escort work is allowed in the slot.
- `reefer_plug_available`: whether the slot has a powered reefer position.
- `max_loaded_weight_tons`: maximum loaded cargo weight that may be handled in
  the slot.
- `slot_cost`: handling charge for assigning a used container to the slot.

`data/container_handling_requirements.csv`

- `container_type`: equipment type.
- `forklift_hours`: forklift/yard crew hours consumed by one scheduled
  container.
- `inspection_hours`: seal, liner, telemetry, or DG inspection hours consumed
  by one scheduled container.
- `dg_escort_units`: supervised dangerous-goods escort unit consumption.
- `reefer_plug_units`: powered reefer plug consumption.

`data/bay_resource_capacity.csv`

- `period_id`: shared loading period.
- `max_scheduled_containers`: maximum number of containers that may be handled
  in the period.
- `forklift_hours`, `inspection_hours`, `dg_escort_units`,
  `reefer_plug_slots`: resource capacity in the period.
- `max_loaded_weight_tons`: maximum total loaded cargo weight handled in the
  period.

`data/wave_loading_deadlines.csv`

- `wave`: shipment wave.
- `max_sequence`: latest loading-slot sequence allowed for that wave.

`data/sku_sequence_rules.csv`

- SKU-level loading sequence rules. A SKU may have minimum or maximum slot sequence limits, and may also have a weighted-average latest sequence based on where its units are actually loaded.

`data/container_type_policy.csv`, `data/appointment_calendar.csv`,
`data/customs_notes.csv`, and `data/quality_context.csv`

- contextual operating information. These tables may help interpret the
  scenario, but the binding numerical rules are in the rule tables above.

## Operational Rules

Load all required units exactly. Quantities are integer counts.

Use only compatible container-SKU combinations. General compatibility follows
the container and SKU attributes: chilled SKUs require reefer equipment,
dangerous-goods SKUs require dangerous-goods approval, liner-required SKUs need
a liner, and every SKU must meet its minimum security tier. Explicit overrides
in `sku_container_overrides.csv` may further allow or forbid a specific
container-SKU pair.

SKU-specific loading sequence and weighted-average release rules in `sku_sequence_rules.csv` must be satisfied based on the slot chosen for each loaded container.

For every used container, loaded weight must be at least the listed minimum and
at most the listed maximum. Pallet-position usage must not exceed capacity.

Every used container must carry the minimum required dunnage SKU units. When a
container carries A-family export kits, it must also carry the required amount
of C-family cushion inserts in that same container.

SKU pairs listed in `pair_conflicts.csv` cannot be loaded together in the same
container.

Wave and lane commitments must be satisfied by summing the quantities loaded
onto containers assigned to the relevant wave or lane. Lane-SKU balance rules
must also be satisfied for the listed audited, kitting, or documentation cargo.

Family weight-share rules limit how much of a used container's loaded weight
may come from listed SKU families.

SKU split rules limit how many units of a controlled SKU can appear in a single
container and may require that the SKU be spread across multiple containers.

Customs-window capacity rules limit both the number of used containers and the
total loaded cargo weight assigned to each appointment window.

Lane documentation rules require enough documentation/sample cartons on a lane
relative to the audited cargo loaded to that same lane.

Each used container must be scheduled in exactly one loading slot. The selected
slot must match the container's customs window, accept its equipment type, meet
the shipment-wave deadline, and provide any required dangerous-goods or reefer
capability. At most one container can use the same bay-time slot.

For each loading period, scheduled containers consume forklift hours,
inspection hours, dangerous-goods escort units, reefer plug slots, and loaded
weight capacity according to their equipment type and submitted cargo. Period
capacities may not be exceeded.

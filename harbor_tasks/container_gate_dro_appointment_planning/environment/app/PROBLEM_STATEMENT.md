# Container Gate DRO Appointment Planning

You are advising the landside planning team for a medium-size container
terminal. Build a same-day appointment plan that controls truck arrivals before
the operating scenario is known, then provide a scenario response plan that
shows how the terminal would admit and serve trucks after demand and yard
capacity conditions are revealed.

# Container Gate DRO Appointment Planning

## Planning Goal

A container terminal must publish truck appointment quotas for a single day
before the exact operating conditions are known. The quotas control how many
appointments of each truck class are offered in each hourly slot. The terminal
also decides how many extra cross-trained yard teams to pre-position at each
yard block and slot. After the scenario is known, the terminal may admit actual
truck demand up to the published quotas and must assign every admitted truck to
an eligible yard block for service in the same or a later slot.

The score rewards low operating cost, high throughput, short queues, and
resilience to bad demand/capacity scenarios. Scenario costs are evaluated under
a distributionally robust stress rule: empirical scenario probabilities matter,
but the upper tail of expensive scenarios receives extra weight. This means a
plan that performs well only in the average scenario can score poorly.

## Public Data

All public data is under `data/`.

- `config.json`: global planning parameters, quota limits, labor cost, queue
  ramp limit, and tail-risk scoring settings.
- `time_slots.csv`: hourly gate slots, gate capacity, queue limit, reefer
  inspection limit, drayage exposure cap, and minimum slot quota.
- `truck_classes.csv`: truck classes, allowed appointment slots, shortage and
  waiting costs, exposure units, special flags, and latest service slot.
- `yard_blocks.csv`: yard blocks, served flow types, base work capacity,
  maximum extra teams, and special capabilities.
- `class_block_eligibility.csv`: feasible truck-class to yard-block service
  pairs, including work units and handling costs.
- `scenarios.csv`: empirical operating scenarios and probabilities.
- `scenario_demand.csv`: truck demand by scenario, slot, and class.
- `scenario_block_capacity.csv`: scenario-specific block productivity
  multipliers by slot.
- `slot_class_mix_limits.csv`: slot-level limits for classes that compete for
  the same manual inspection, escort, or fire-marshal lane.
- `team_pool_limits.csv`: limits on extra yard teams that can be borrowed by
  related blocks from the same swing labor pool.
- `scenario_service_commitments.csv`: scenario-specific minimum service
  commitments that must be completed by a listed slot.

## Decisions

Submit a single `solution.csv` with these columns:

```csv
row_type,scenario_id,slot_id,class_id,block_id,value
```

Use these row types:

- `quota`: first-stage appointments offered for one truck class in one slot.
  Leave `scenario_id` and `block_id` blank.
- `team`: first-stage extra yard teams placed at one block in one slot. Leave
  `scenario_id` and `class_id` blank.
- `admit`: scenario response, trucks admitted at the gate for one class and
  appointment slot. Leave `block_id` blank.
- `service`: scenario response, trucks served by one yard block in one service
  slot.

All values must be nonnegative integers. Missing rows are treated as zero.

## Hard Rules

Quota and team rows are first-stage decisions. They must be identical for all
scenarios because they are committed before the scenario is known.

Truck quotas may only be offered in the `allowed_slots` listed for that truck
class. Each slot has a minimum total quota, and the full-day quota total must
stay within the minimum and maximum totals in `config.json`. The total quota
from one slot to the next cannot change too abruptly; this reflects how
drayage carriers and traffic control staff react badly to sharp published
appointment swings.

Extra yard teams are limited by each block's `max_extra_teams` and by the
slot-wide `max_extra_teams_per_slot` in `config.json`. Related yard blocks may
also draw from a shared swing-team pool. For each row in `team_pool_limits.csv`,
the sum of extra teams placed on the listed blocks in that slot must respect the
pool cap.

In each scenario, admitted trucks for a class and slot cannot exceed both the
published quota and the realized demand. The total admitted volume in a slot
must respect the scenario-adjusted gate capacity. Reefer admissions in a slot
must respect the slot's reefer inspection limit, and total drayage exposure in
the slot must respect the slot exposure cap.

Some classes use the same manual inspection lane, escort crew, or fire-marshal
clearance channel. For every row in `slot_class_mix_limits.csv`, the total
admissions of the listed classes in that slot must not exceed the listed cap.
This can bind even when the ordinary gate capacity and reefer limit still have
room.

Every admitted truck must eventually be served by an eligible yard block. A
truck class may be served only by the blocks listed in
`class_block_eligibility.csv`, and no service may occur after that class's
`latest_service_slot`. Service before admission is not allowed: for every
scenario, class, and time prefix, cumulative service cannot exceed cumulative
admissions. The remaining cumulative admitted-but-not-served trucks form the
terminal queue, and it must stay within each slot's queue limit.

Some export, reefer, hazardous, and out-of-gauge classes carry
`cutoff_zero_queue = 1`. For these classes, no admitted truck may remain in the
queue after its latest service slot. This models rail cutoff, documentation,
escort, or inspection clearance deadlines.

Some operating scenarios also contain hard service commitments, listed in
`scenario_service_commitments.csv`. These rows represent rail closeout,
customs-exam release, escort booking, or hazardous-material clearance promises.
For each row, cumulative service for the listed scenario and class must reach
the listed minimum by the specified slot.

Each yard block and scenario-slot has limited work capacity. Base block
capacity is adjusted by the scenario multiplier and by any extra teams assigned
to that block and slot. Service consumes the work units listed for the
class-block pair.

## Scoring

The checker first rejects infeasible or malformed submissions. For feasible
submissions, lower score is better.

The fixed cost includes appointment administration and the cost of extra yard
teams. Each scenario cost includes handling cost, penalties for demand that is
not admitted, and queue waiting cost. Scenario costs are combined using the
empirical probabilities and an additional tail-risk term controlled by
`tail_risk_alpha` and `tail_risk_weight` in `config.json`.

Do not include rows for nonexistent classes, blocks, slots, scenarios, or row
types. Do not write negative or fractional truck counts.

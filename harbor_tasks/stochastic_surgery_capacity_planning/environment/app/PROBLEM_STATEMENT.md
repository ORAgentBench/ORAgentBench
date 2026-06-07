# Stochastic Surgery Capacity Planning
The hospital has a medium-sized weekly elective list, a fixed set of available
OR blocks, primary surgeon availability, daily anesthesia-team limits,
pediatric and cardiac-capable rooms, shared specialty equipment pools, a
time-bucketed PACU, and downstream ward and ICU limits. Emergency cases are not scheduled by you, but the hospital has
supplied weighted stress scenarios that consume room time, PACU space, and
recovery beds. Your submitted elective schedule will be scored by its fixed
planning cost plus expected and tail-risk operating cost across those scenarios.

You are helping a perioperative planning team choose which elective surgeries
to run in next week's operating-room blocks. The hospital wants a plan that is
valuable in normal conditions and still resilient when case durations and
same-day emergency arrivals differ from the forecast.

## Planning Goal

Create a weekly elective surgery plan for the listed cases and operating-room
blocks. Each elective case must either be placed into one compatible block at a
planned start time or deferred. The hospital prefers to schedule high-priority
and time-sensitive cases, but it also wants the plan to remain robust when
surgery durations run long and emergency demand consumes rooms, PACU space,
wards, or ICU beds.

The score first checks whether the submitted plan follows all hard planning
rules. Among feasible plans, lower score is better. The score includes
deferment penalties, lateness penalties, block opening costs, expected overtime
and idle-time cost, expected PACU and downstream bed-overflow cost, and an
additional tail-risk charge for expensive scenarios.

## Cases And Blocks

Each row in `data/surgery_cases.csv` is an elective case. A case has a specialty,
the first day it is clinically ready, a due day, an expected surgery duration,
an anesthesia class, a primary surgeon, an expected PACU stay, a recovery ward,
a planned length of stay, flags for ICU need, pediatric care, high acuity,
infection-control handling, and the shared specialty equipment pool required
for the procedure.

Each row in `data/or_blocks.csv` is an available elective block. A block belongs
to a day and room, has regular staffed minutes, an opening cost, a list of
accepted specialties, and room capability flags. A case can be scheduled in a
block only if:

- the case specialty is accepted by that block;
- the block day is not earlier than the case ready day;
- pediatric cases use pediatric-capable blocks;
- cardiac-monitoring cases use cardiac-capable blocks;
- ICU-direct cases use blocks marked for direct ICU transfer.

A block also has a maximum number of elective cases and a maximum number of
high-acuity cases. Opening a block for at least one elective case incurs its
listed opening cost. Blocks with no elective cases do not need sequence rows.

## Sequencing And Infection-Control Rules

For every scheduled case, provide a positive integer sequence within its block
and a planned `start_minute`, measured from the beginning of the block's day.
Sequences in the same block must be unique. Planned starts in the same block
must follow sequence order: the first case cannot start before the setup time
in `data/config.json`, and every later case must leave the listed turnover time
after the previous case's expected duration. The planned expected finish may use
the regular block time plus the maximum planned overtime buffer in
`data/config.json`.

Infection-control cases require terminal cleaning. At most one such case may be
placed in a block, and if present it must be the final elective case in that
block. This rule is hard even when the stochastic scenarios make the block run
late.

## Surgeon Availability

Each elective case lists its primary surgeon in `data/surgery_cases.csv`.
Surgeon rows in `data/surgeons.csv` give specialty credentials, available days,
maximum scheduled minutes per day, and maximum elective cases per day. A
scheduled case must use its listed primary surgeon on an available day, and the
surgeon's scheduled cases may not overlap in real time across different rooms.
Use each case's planned `start_minute` and expected duration for the hard
surgeon-overlap check.

## Shared Equipment And Sterile Tray Pools

Many procedures need a scarce equipment stack or sterile loaner tray set that
is shared across rooms. `data/equipment_pools.csv` lists each equipment pool,
the number of usable units, specialty eligibility, sterile-processing
turnaround after a case, and the maximum number of times the pool can be used
on a day. A scheduled case must use the equipment pool listed on its case row.
Cases using the same pool on the same day may run in parallel only up to the
listed unit count. After a case finishes, its pool unit remains unavailable
until the turnaround time has passed. These checks use the submitted planned
start times and expected durations.

## Anesthesia Limits

`data/anesthesia_limits.csv` gives the maximum number of scheduled elective
cases by day and anesthesia class. These are daily staffing limits and are hard
rules. Emergency arrivals in the scenario file are already reflected in the
stochastic cost terms; do not add them to these elective daily limits.

## Recovery Capacity

Scheduled cases first consume PACU capacity after surgery, then downstream
beds. `data/pacu_capacity.csv` gives time-bucketed PACU capacity by day. A
case's PACU occupancy begins when it finishes in the scenario timeline and
lasts for its listed PACU minutes. PACU overflows are allowed in the score but
are expensive.

For a case scheduled on day `d`, the ward stay begins on day `d` and lasts for
its listed number of nights. ICU-direct cases also consume one ICU bed on the
surgery day. Capacity rows in `data/recovery_capacity.csv` and
`data/icu_capacity.csv` cover the planning week plus spillover nights.

Scenario rows may add emergency PACU, ward, or ICU occupancy. Bed overflows are
allowed in the score but are expensive, especially for ICU.

## Stochastic Scenario Costs

`data/scenarios.csv` contains weighted operating scenarios. A scenario changes
elective surgery durations by anesthesia class, adds extra minutes for
high-acuity cases, and may introduce one emergency case into a specific
room-day. The emergency minutes consume regular staffed time in that room-day.

For each block and scenario, room utilization includes scheduled elective case
durations, setup and turnover time, plus any emergency minutes assigned to that
room-day. Planned `start_minute` values determine the baseline order. In a
scenario, if a case runs long enough to push the next planned case, the later
case is delayed after turnover; overtime and idle time are measured from the
resulting room finish relative to the block's regular staffed minutes. PACU and
downstream occupancy include scheduled elective recovery load plus scenario
emergency demand.

The final score combines the probability-weighted scenario cost with a
tail-risk term. This makes it risky to pack all fragile cases into a plan that
looks cheap on average but performs badly in the long-duration emergency
scenarios.

## Data Dictionary

`data/config.json`

- `first_case_setup_minutes`: room setup time when a block is opened.
- `turnover_minutes`: changeover time between scheduled elective cases.
- `overtime_cost_per_minute`: cost for minutes beyond regular block time.
- `idle_cost_per_minute`: cost for unused staffed time in an opened block.
- `ward_overflow_cost_per_bed_night`: penalty for each ward overflow bed-night.
- `icu_overflow_cost_per_bed_night`: penalty for each ICU overflow bed-night.
- `pacu_bucket_minutes`: minute width of PACU capacity buckets.
- `pacu_overflow_cost_per_bed_hour`: penalty for each PACU overflow bed-hour.
- `max_planned_overtime_minutes`: latest allowed planned expected finish beyond
  regular block time.
- `tail_risk_alpha`: confidence level for the tail-risk charge.
- `tail_risk_weight`: multiplier applied to the tail-risk charge.
- `tardiness_cost_per_priority_day`: lateness cost per priority point and day.

`data/surgery_cases.csv`

- `case_id`: case identifier.
- `specialty`: surgical specialty.
- `ready_day`, `due_day`: scheduling window information.
- `expected_duration_min`: base expected room time.
- `priority_weight`: weight used for lateness.
- `defer_penalty`: cost of not scheduling the case this week.
- `anesthesia_type`: regional, general, or complex.
- `primary_surgeon`: surgeon responsible for the case.
- `pacu_minutes`: expected PACU stay after surgery.
- `ward`: downstream ward used after surgery.
- `los_nights`: planned ward length of stay.
- `icu_need`: whether an ICU bed is needed on the surgery day.
- `pediatric`: whether pediatric-capable facilities are required.
- `high_acuity`: whether the case counts against high-acuity limits.
- `infection_flag`: whether terminal-cleaning sequencing is required.
- `needs_cardiac_monitoring`: whether a cardiac-capable block is required.
- `equipment_pool`: shared equipment or sterile-tray pool required by the case.

`data/surgeons.csv`

- `surgeon_id`: surgeon identifier.
- `specialties`: pipe-separated specialties the surgeon may cover.
- `available_days`: pipe-separated days when the surgeon is available.
- `max_minutes_per_day`: maximum expected elective operating minutes per day.
- `max_cases_per_day`: maximum number of elective cases per day.

`data/equipment_pools.csv`

- `equipment_pool`: equipment or sterile-tray pool identifier.
- `description`: operational description of the shared resource.
- `allowed_specialties`: pipe-separated specialties allowed to use the pool.
- `units`: number of pool units available at the same time.
- `turnaround_minutes`: post-case sterile processing or reset time before reuse.
- `max_uses_per_day`: daily use limit for that pool.

`data/or_blocks.csv`

- `block_id`: block identifier.
- `day`: surgery day.
- `room`: operating room.
- `regular_minutes`: staffed minutes before overtime.
- `open_cost`: fixed cost if any elective case is assigned.
- `allowed_specialties`: pipe-separated accepted specialties.
- `pediatric_capable`, `cardiac_capable`, `icu_direct`: capability flags.
- `max_cases`: maximum elective cases in the block.
- `max_high_acuity`: maximum high-acuity elective cases in the block.

`data/anesthesia_limits.csv`

- `day`: surgery day.
- `anesthesia_type`: staffing category.
- `max_cases`: maximum scheduled elective cases in that category and day.

`data/pacu_capacity.csv`

- `day`: surgery day.
- `bucket_start_minute`, `bucket_end_minute`: active PACU time bucket.
- `capacity`: number of PACU bays available in that bucket.

`data/recovery_capacity.csv`

- `night`: recovery night.
- `ward`: ward identifier.
- `capacity`: available elective-plus-emergency ward beds.

`data/icu_capacity.csv`

- `night`: recovery night.
- `capacity`: available ICU beds.

`data/scenarios.csv`

- `scenario_id`: scenario identifier.
- `probability`: scenario probability.
- `regional_factor`, `general_factor`, `complex_factor`: duration multipliers.
- `high_acuity_extra_min`: extra minutes for high-acuity cases.
- `emergency_day`, `emergency_room`, `emergency_start_minute`,
  `emergency_minutes`: emergency room load.
- `emergency_pacu_minutes`: PACU stay for the scenario emergency case.
- `emergency_ward`, `emergency_ward_night`, `emergency_ward_beds`: ward load.
- `emergency_icu_night`, `emergency_icu_beds`: ICU load.

## Submission Format

Submit exactly one row per elective case:

```csv
row_type,case_id,block_id,sequence,start_minute,decision
case,S001,D1_OR1,1,15,schedule
case,S002,D1_OR1,2,250,schedule
case,S036,,,,defer
```

Use one row for every case in `data/surgery_cases.csv`. For scheduled cases,
set `decision` to `schedule`, provide a valid `block_id`, give a positive
integer `sequence` within that block, and provide `start_minute` as the planned
case start measured from the beginning of that block's day. For deferred cases,
set `decision` to `defer` and leave `block_id`, `sequence`, and `start_minute`
blank.

For scheduled cases, leave no blank `block_id`, `sequence`, or `start_minute`.
For deferred cases, leave `block_id`, `sequence`, and `start_minute` blank. Do
not include rows for emergency cases; they are represented only through the
scenario data.

# Problem Statement
You are helping a hospital ward build a 31-day nurse roster from a processed
real nurse rostering instance. Read the problem statement and data files as the
source of truth. The important work is to understand the ward's staffing needs,
contract rules, special roster states, skill requirements, and soft preferences
well enough to produce a high-quality schedule.

## Healthcare Context

A hospital ward needs a 31-day nurse roster. The data are processed from the
smallest public real instance, `W7-01`, released with Ceschia et al. (2023),
with a small multi-skill augmentation added for this benchmark.

The roster records which nurse is assigned to which day, detailed shift, and
clinical role. A nurse can have at most one roster state on a day. If a
nurse-day is omitted from the submitted file, that day is treated as rest.

The source instance had one clinical skill. This benchmark version expands the
roles to make skill coverage part of the scheduling problem:

- `Skill_1`: general bedside nursing.
- `Skill_2`: charge nurse / senior coordination.
- `Skill_3`: medication and IV therapy.

Schedules are scored by their staffing quality, compliance with ward rules, and
use of avoidable exceptions. Better rosters keep hard ward requirements intact
and avoid unnecessary penalties.

## Data Dictionary

`data/days.csv`

- `day`: day identifier used in the solution.
- `date`: calendar date.
- `day_index`: chronological order.
- `weekday`: weekday label.
- `is_weekend`, `is_sunday`, `is_holiday`: calendar flags.
- `weekend_id`: weekend group used for weekend-related rules.

`data/shifts.csv`

- `shift_id`: detailed shift identifier.
- `period`: broad shift period, such as `Day`, `Early`, or `Late`.
- `start_minute`: start time measured from midnight.
- `duration_minutes`: shift length.
- `is_night`: flag used by night-spacing rules.
- `description`: human-readable shift description.

`data/skills.csv`

- `skill_id`: clinical or coordination role.
- `description`: skill description.

`data/contracts.csv`

- `contract_id`: contract identifier.
- `min_assignments`, `max_assignments`: allowed range for counted roster
  assignments.
- `min_work_minutes`, `max_work_minutes`: allowed range for total work minutes.
- `average_work_minutes`: source average time used to convert counted roster
  assignments into work minutes.
- `working_weekdays`: weekdays on which explicit `A` and `S` status rows count
  toward assignment and work-minute totals.
- `max_consecutive_working_days`: longest allowed stretch of counted work.
- `max_consecutive_days_off`: longest allowed stretch away from counted work.
- `min_rest_minutes`: baseline rest requirement between assignments on
  consecutive days.
- `max_sundays`, `max_weekends`, `max_holidays`: calendar-work limits.
- `complete_weekend`: if enabled, the weekend should be handled as a pair of
  days rather than one isolated worked day.
- `minimum_night_gap_days`: spacing requirement between night assignments.

`data/contract_rest_rules.csv`

- `contract_id`: contract to which the rule applies.
- `number_of_consecutive_assignments`: counted assignment streak that triggers
  the rest rule.
- `min_rest_minutes`: rest expected before the following detailed shift.
- `rule_note`: explanation. In W7-01, every contract requires 660 minutes after
  one assignment and 2100 minutes after six consecutive counted assignments.

`data/contract_dayoff_rules.csv`

- `contract_id`: contract to which the rule applies.
- `number_of_preceding_working_days`: counted work streak that triggers
  recovery.
- `min_days_off`: recovery days expected immediately after that streak.
- `rule_note`: explanation. In W7-01, six consecutive counted assignments are
  followed by a recovery day.

`data/period_consecutiveness_rules.csv`

- `skill_id`, `period`: period run controlled by the rule. A blank `skill_id`
  means the run is counted across all skills in that period.
- `min_consecutive_assignments`, `max_consecutive_assignments`: allowed run
  length for the period.
- `rule_note`: explanation. W7-01 limits `Day` and `Early` runs to 6 days and
  `Late` runs to 2 days.

`data/nurses.csv`

- `nurse_id`: nurse identifier.
- `name`: display name; in this processed instance it matches the source nurse
  ID.
- `contract_id`: contract in `contracts.csv`.
- `gender`: source nurse attribute.

`data/nurse_skills.csv`

- `nurse_id`, `skill_id`, `shift_id`: allowed nurse-shift-skill combination.
- `standard`: whether the combination is normal for the nurse. Nonstandard
  combinations are allowed but penalized.
- Advanced skill eligibility is deliberately sparse. A nurse may be eligible for
  a detailed Early shift as general nursing but not as charge or medication.

`data/coverage_requirements.csv`

- `day`, `period`, `skill_id`: staffing need for a day, period, and skill.
- `min_required`: minimum staffing target. Shortfalls are strongly discouraged.
- `optimal_required`: preferred staffing level. Shortfalls from this level are
  discouraged.
- `max_allowed`: maximum staffing level.
- The original W7-01 Early demand has been split into general, charge, and
  medication roles. Active Early days prefer 8 general nurses, 1 charge nurse,
  and 1 medication/IV nurse.

`data/shift_forbidden_successions.csv`

- `previous_shift_id`, `next_shift_id`: detailed shift pair that should not be
  used on consecutive days for the same nurse.
- `rule_note`: explanation.

`data/preassignments.csv`

- `preassignment_id`: rule identifier.
- `nurse_id`, `day`: affected nurse and day.
- `assignment_type`: fixed shift, fixed status, fixed rest, or fixed off.
- `shift_id`, `skill_id`: required detailed shift-skill for fixed-shift rows,
  or a required status code such as `A` for fixed-status rows.
- `hard`: whether the row is mandatory.
- `penalty`: cost of violating a soft row.
- `rule_note`: explanation.

`data/preferences.csv`

- `preference_id`: rule identifier.
- `nurse_id`, `day`: affected nurse and day.
- `preference_type`: request to prefer off, avoid an assignment, or prefer an
  assignment.
- `shift_id`, `skill_id`: optional shift-skill filter.
- `penalty`: cost of not meeting the preference.

`data/incompatibilities.csv`

- `rule_id`: rule identifier.
- `nurse_id_a`, `nurse_id_b`: nurse pair.
- `scope`: whether the pair is about a same-day conflict or same-shift
  conflict.
- `shift_id`: optional detailed shift filter.
- `hard`: whether the incompatibility is mandatory.
- `penalty`: cost of violating a soft incompatibility.
- `rule_note`: explanation.

`data/workteam_rules.csv`

- `rule_id`: rule identifier.
- `day_scope`: days to which the rule applies.
- `shift_id`: detailed shift to which the rule applies.
- `nurse_ids`: eligible team members.
- `min_members`: preferred or required team presence.
- `hard`: whether the team rule is mandatory.
- `penalty`: cost per missing team member for a soft rule.
- `rule_note`: explanation.

`data/charge_coverage_rules.csv`

- `rule_id`: rule identifier.
- `day_scope`: days to which the rule applies.
- `period`: period whose staffing triggers the rule.
- `skill_id`: required charge skill. If blank, any listed nurse assigned in the
  period can satisfy the rule.
- `nurse_ids`: charge-capable nurse pool.
- `min_members`: expected number of charge-capable nurses when the period is
  staffed.
- `hard`: whether the row is mandatory.
- `penalty`: cost per missing charge-capable nurse for a soft row.
- `rule_note`: explanation.

`data/fairness_rules.csv`

- `rule_id`: rule identifier.
- `metric`: workload quantity being balanced.
- `day_scope`: days included in the balance check.
- `period`, `skill_id`, `status_code`: optional filters used by the metric.
- `nurse_ids`: nurses included in the fairness group.
- `allowed_difference`: tolerated gap between the most and least assigned
  nurses in the group.
- `hard`: whether the row is mandatory.
- `penalty`: cost for imbalance above the tolerated gap.
- `rule_note`: explanation.

`data/config.json`

- `objective_weights`: weights used by the evaluator for staffing and avoidable
  exceptions.
- `special_status_codes`: source non-coverage status codes. `A` and `S` are
  explicit roster states; `R` is rest and may be omitted in submissions.
- `mip_gap`: reference MIP relative gap, set to `0.0005` (0.05%).
- `real_instance_stats`: scale summary of the processed W7-01 instance.
- `solution_schema`: required submitted CSV layout.
- `source_paper`: bibliographic metadata and source links.

## Ward Scheduling Requirements

The submitted roster should respect daily assignment limits, nurse eligibility,
fixed roster states, staffing needs, employment contracts, rest rules, and the
ward's special staffing policies.

A detailed shift covers exactly one skill. For example, assigning a nurse to
`Skill_2` charge coverage does not also count that nurse toward `Skill_1`
general coverage. `A` and `S` are explicit non-coverage roster states; they use
a blank `skill_id` and count toward contract totals only on the contract's
working weekdays. `R` means rest and can be omitted.

Coverage is checked separately by day, period, and skill. Assignments count
toward the period of their detailed shift and the skill chosen in the solution.
Active Early days include general nursing, charge coordination, and medication
coverage needs.

Contract rules control how many assignments a nurse receives, how much working
time is accumulated, how long work and off stretches may be, how much rest is
available between consecutive-day shifts, and how Sundays, holidays, weekends,
night spacing, and complete weekends are handled.

The real-world special rules add a few details that are common in ward
rostering:

- Long stretches of counted work need extra recovery time before the next
  detailed shift.
- After six consecutive counted assignments, the following day is treated as a
  recovery day.
- Consecutive runs in the same broad period are limited; `Late` runs are kept
  especially short.
- Some nurse pairs should not be rostered together on the same day or same
  shift.
- When an Early period is staffed, the ward prefers charge-qualified coverage
  from the listed nurse pools.
- Charge, medication, and weekend workload should be shared reasonably within
  the listed groups.

## Required Output

Create the submission artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the ward
  rules and scoring priorities.
- `solution.csv`: the roster.
- `solve_log.md`: what you ran, the resulting score, and any relevant solver
  or feasibility notes.

The `solution.csv` file must use this schema:

```csv
nurse_id,day,shift_id,skill_id
Nurse_1,D03,Shift_7,Skill_1
Nurse_2,D01,Shift_7,Skill_3
Nurse_3,D01,Shift_4,Skill_2
Nurse_1,D07,A,
```

Use one row per non-rest roster state. Detailed shift rows include a skill.
Rows for source status codes such as `A` and `S` use a blank `skill_id`. `R`
means rest and may be omitted; an omitted nurse-day is interpreted as rest.

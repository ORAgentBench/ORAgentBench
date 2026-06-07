# Agent Brief: German OR Weekly Surgery Scheduling

You are helping the operating-room management office of a specialized-care
German hospital prepare next week's general-surgery program.

# Problem Statement

## Background

The hospital has a one-week list of elective and time-sensitive cases. The case
mix and process-time summaries come from a public German operating-room
benchmarking data set. Each case has an OPS procedure code, patient type,
surgical team, clinical timing notes, and procedure characteristics. Rooms have
different opening hours, equipment, infection-control suitability, and shared
anesthesia coverage.

The OR office wants a plan that can actually be run: patients should be placed
on suitable days and rooms, teams and shared equipment should not be overbooked,
PACU pressure should remain manageable, and the week should preserve protected
capacity for high-priority work.

## Planning Goal

Prepare a weekly OR program that the hospital could hand to its surgical
coordinator. The plan should cover committed cases, avoid operational conflicts,
respect clinical timing, and make good use of staffed room time without creating
unnecessary overtime or downstream recovery pressure.

The hospital prefers a reliable plan over a packed but fragile one. A slightly
earlier, cleaner, and more balanced schedule is usually better than one that
depends on every case finishing exactly at its historical mean.

## How To Read the Time Data

The submitted start time is when the patient enters the operating-room workflow
for anesthesia induction. The process steps in `data/process_steps.csv` describe
how the historical duration summaries in `data/case_types.csv` relate to the
work inside and around the room.

The published duration values are planning summaries, not promises. The OR team
uses them to judge room occupancy, anesthesia attention, recovery demand,
cleaning/reset time, and whether a day is likely to run late.

## Case Commitments and Timing

Every case in `data/cases.csv` needs a decision. Cases already committed to the
week should appear on the schedule. Lower-priority flexible cases may be moved
out of the week when that is the responsible choice, but doing so is not viewed
as free.

The day labels in the case list are clinical timing notes:

- `earliest_day`: the case should not be planned before this day.
- `target_day`: the day the coordinator would like to use.
- `latest_day`: the last day the team considers clinically acceptable for this
  planning cycle.

For same-day-admit inpatients, the ward does not want the patient brought into
the OR before the admission workflow is ready. Long major cases are normally
started in the morning unless the case row says that a late start is acceptable.
Outpatients need enough time to recover before the outpatient desk closes for
that day.

Some cases share a `paired_case_group`. These are same-patient or tightly linked
episodes. Keep them together as an operational bundle rather than scattering
them around the week.

## Rooms, Teams, and Shared Resources

Rooms differ by opening hours, equipment, infection-control suitability, and
anesthesia pod. Room-level calendars are in `data/room_calendar.csv`; room
capabilities are in `data/rooms.csv`.

The surgical team on a case must be available when its work is taking place.
Teams can cover only so many cases in a day and need handoff time between cases.
The notes in `data/team_availability.csv` are meant to reflect clinics,
rounding, and staffing limitations.

Some equipment is shared across the OR suite. When a case type indicates that a
shared device is needed, the device should not be promised to another room at
the same time. Rooms also have built-in capability differences, so the presence
of a shared device does not make every room suitable for every case.

Rooms OR1 and OR3 share an anesthesia pod. The anesthesia team is most tightly
needed at the beginning and end of a case. Coordinators often forget this
because the middle of the surgery can look conflict-free on the room board.

## Recovery, Cleaning, and Protected Capacity

PACU capacity is listed in broad time bands. The schedule should not create a
recovery surge that the ward cannot staff.

Cleaning/reset time follows each case before the room can accept the next
patient. Isolation or terminal-clean cases take extra care. Clean cases should
not be placed after contaminated or isolation work in the same room unless the
room is effectively ending that day.

Protected windows are listed in `data/protected_windows.csv`. They are not idle
time. They are reserved for high-priority access and should not be consumed by
ordinary elective work just because there is a visible gap on the room board.

## Modeling Rules To Infer From the Notes

The data is written like an OR coordinator packet, but the intended model is a
weekly scheduling problem with these enforceable rules:

- Decide exactly once for every case: scheduled during the week or postponed.
  Cases with `must_schedule = 1` cannot be postponed.
- Scheduled cases must use a listed planning day, room, and start time aligned
  to the grid in `data/config.json`.
- The selected day must be between `earliest_day` and `latest_day`; deviations
  from `target_day` are allowed but undesirable.
- A case can use only a room whose service groups and capabilities cover the
  case type's procedure group, equipment flags, and isolation requirement.
- Room occupancy runs from anesthesia induction through emergence, cleaning,
  reset buffer, and any terminal-clean extra time.
- The surgical team is needed from the end of anesthesia induction through the
  surgical lead-out step. Team daily availability, daily case limits, and
  handoff gaps all apply.
- Shared equipment is needed during the surgical-team interval whenever the
  case type has the corresponding requirement flag.
- Anesthesia pods are needed during induction and emergence, including the
  handoff gap in `data/config.json`; rooms sharing the same pod cannot demand
  attention at the same time.
- PACU occupancy starts when the patient leaves the room workflow and lasts for
  the case type's default recovery time. Demand must fit the day/time-band
  capacities in `data/pacu_capacity.csv`.
- Same-day-admit inpatients should not start before 09:00. Outpatient recovery
  must finish before the outpatient desk closes for that day.
- Long cases, as defined by `long_case_threshold_minutes` in
  `data/config.json`, should not start after `long_case_latest_start_minute`
  unless `late_long_case_ok = 1`.
- Cases in the same nonblank `paired_case_group` must be scheduled together in
  the same room and day, without another case between them, and with no more
  than `paired_case_max_gap_minutes` between the first room cleanup and the next
  start.
- A clean case should not follow a contaminated or isolation case in the same
  room-day program.
- Protected windows may be used only by cases whose priority is at least as
  urgent as the listed `protected_for_priority_at_most` threshold.

## Data Dictionary

`data/config.json`

- Source citation, planning-day labels, minute convention, and shared policy
  parameters used by the public data files.

`data/cases.csv`

- One row per case to decide.
- Includes OPS code, patient type, surgical team, priority, timing notes,
  same-day-admit flag, preferred room when one exists, and paired-case group.

`data/case_types.csv`

- Procedure-level historical process summaries derived from the German OR
  benchmarking data set.
- Includes process-time means, variability summaries, recovery estimate,
  equipment needs, and contamination/cleaning notes.

`data/process_steps.csv`

- Human-readable process-step guide for interpreting the time summaries.

`data/rooms.csv`

- Room capabilities, supported service groups, equipment built into the room,
  infection-control suitability, and anesthesia pod assignment.

`data/room_calendar.csv`

- Daily room opening, regular staffed end, and latest acceptable exit.

`data/teams.csv` and `data/team_availability.csv`

- Surgical teams, their service scope, daily availability, daily case load
  expectations, and whether evening work is staffed.

`data/equipment.csv`

- Shared equipment pools used by some procedure types.

`data/pacu_capacity.csv`

- Recovery bed capacity by day and time band.

`data/protected_windows.csv`

- OR time that the coordinator has reserved for high-priority access.

## Public Data Schema

`data/cases.csv`

- `case_id`: anonymized case identifier.
- `ops_code`, `patient_type`: key into `data/case_types.csv`.
- `procedure_group`, `complexity_band`: clinical grouping used for room and
  team suitability.
- `surgical_team_id`: team expected to perform the case.
- `priority_level`: lower values indicate more urgent access.
- `must_schedule`: 1 if postponement is not allowed.
- `earliest_day`, `target_day`, `latest_day`: clinical timing window.
- `same_day_admit`, `late_long_case_ok`: timing-policy flags.
- `preferred_room_id`: soft room preference, blank if none.
- `paired_case_group`: linked-case bundle, blank if independent.
- `clinical_note`: optional note for human interpretation.

`data/case_types.csv`

- `ops_code`, `patient_type`: procedure/patient category key.
- `historical_class_size`: source case-mix size signal.
- `procedure_group`, `complexity_band`: planning categories.
- `an_induction_mean`, `surgical_lead_in_mean`,
  `incision_to_closure_mean`, `surgical_lead_out_mean`,
  `an_emergence_mean`: process-time components in minutes.
- `cleaning_mean`, `cleaning_sd`, `total_or_mean`, `total_or_sd`:
  cleaning and total-duration planning summaries.
- `default_recovery_minutes`: PACU stay estimate.
- `requires_lap_tower`, `requires_flex_scope`, `requires_ultrasound`,
  `requires_isolation_capable_room`: capability requirements.
- `contamination_level`, `terminal_clean_after`: cleaning and sequencing
  information.

`data/rooms.csv`

- `room_id`, `room_name`: room identifier and label.
- `service_groups`: semicolon-separated procedure groups suitable for the
  room.
- `has_lap_tower`, `has_flex_scope`, `has_ultrasound`,
  `isolation_capable`: room capability flags.
- `anesthesia_pod_id`: shared anesthesia coverage group.

`data/room_calendar.csv`

- `day`, `room_id`: staffed room-day.
- `open_start_minute`, `regular_end_minute`, `latest_exit_minute`: daily room
  timing limits in minutes after midnight.
- `staffed_evening`: whether evening staffing exists for the room-day.

`data/team_availability.csv`

- `team_id`, `day`: team-day row.
- `available_start_minute`, `available_end_minute`: team work interval.
- `max_cases`: daily number of cases the team can cover.
- `evening_allowed`: whether evening work is staffed.
- `note`: operational note.

`data/equipment.csv`

- `equipment_id`, `display_name`: shared equipment pool.
- `quantity`: number of concurrent uses available.
- `use_note`: human-readable policy note.

`data/pacu_capacity.csv`

- `day`, `start_minute`, `end_minute`: PACU staffing band.
- `beds_available`: maximum simultaneous recovery patients in that band.

`data/protected_windows.csv`

- `day`, `room_id`, `start_minute`, `end_minute`: protected room interval.
- `protected_for_priority_at_most`: maximum numeric priority level allowed to
  consume the interval.
- `note`: reason for the protected access.

## Submission Format

Submit one row for every case:

```csv
case_id,status,day,room_id,planned_start_minute
C001,scheduled,D2,OR1,480
C066,postponed,,,
```

For scheduled cases, `day`, `room_id`, and `planned_start_minute` are required.
For postponed cases, leave those fields blank.

# Problem Statement

You are an optimization agent helping HarborMart schedule frontline staff for a
24-hour convenience store.

## Industrial Context

HarborMart operates 24 hours a day. Staffing needs change throughout the week
because of morning delivery activity, lunch traffic, evening commuter demand,
promotion periods, and overnight safety requirements.

The store uses predefined shift templates. Each template specifies a role, start
period, duration, contract type, cost, and whether it can support handoff
coverage. Staff roles can contribute to multiple skill requirements. For
example, a lead may provide lead coverage while also helping with cashier work
when needed. Special operational skills, such as cold-chain receiving coverage,
are handled through the same role-skill coverage structure.

The planning team must decide how many staff members to assign to each shift
template on each calendar day. The schedule should provide enough coverage in
every operating period while respecting template availability, role skills,
handoff needs, lead-continuity requirements, night-recovery rules, weekly
contract limits, relief-staff limits, and the weekly labor budget.

A compact optimization model can represent the plan by counting staff assigned
to each day-template combination and using a coverage matrix to determine how
those assignments cover periods and skills.

## Planning Decisions

For each calendar day and shift template, decide the number of staff assigned.

The objective is to minimize total weekly labor cost while satisfying all
coverage, availability, handoff, continuity, recovery, contract, relief-share,
and budget requirements.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `integer_tolerance`: evaluator tolerances.
- `relief_share_cap`: maximum share of total assigned staff-counts that may use
  relief templates.
- `solution_columns`: exact required solution schema.

`data/calendar.csv`

- `day`: day key.
- `day_index`: chronological order.
- `day_type`: requirement class used for base staffing requirements and template
  availability.
- `is_delivery_day`, `is_promo_day`: flags that activate selected staffing
  adjustments.
- `business_note`: operating context.

`data/time_periods.csv`

- `period_id`: two-hour operating period key.
- `period_index`: chronological order from midnight.
- `start_hour`, `end_hour`: period boundary.

`data/base_staffing_requirements.csv`

- `day_type`, `period_id`: base staffing requirement key.
- `total_required`: minimum total staff on duty.
- `cashier_required`, `stock_required`, `lead_required`: skill-specific minimum
  coverage requirements.

`data/demand_adjustments.csv`

- Staffing adjustments activated by calendar flags or by specific days.
- `total_add`, `cashier_add`, `stock_add`, `lead_add`: increments added to the
  base staffing requirement for the listed operating period.

`data/shift_templates.csv`

- `template_id`: shift template key.
- `role_id`: role worked by staff assigned to the template.
- `start_period_id`: first covered operating period.
- `duration_periods`: number of consecutive two-hour periods covered.
- `shift_family`: template family.
- `contract_type`: `REGULAR` or `RELIEF`.
- `cost_per_staff`: cost for one staff member assigned to the template.
- `handoff_capable`: indicates whether the template can satisfy handoff
  requirements.
- `template_note`: operating context.

Templates may wrap around midnight when their duration extends past the final
period of the day.

`data/role_skill_coverage.csv`

- `role_id`, `skill`: role-skill coverage key.
- `coverage_units`: amount of coverage one on-duty staff member in the role
  contributes to the listed skill. This table also covers special skills such as
  cold-chain receiving.

`data/template_availability.csv`

- `day_type`, `template_id`: template availability key.
- `allowed`: indicates whether the template may be used for that day type.
- `max_staff_count`: maximum number of staff that may be assigned to that
  template on one day of that type.

`data/handoff_windows.csv`

- `day_type`, `period_id`: handoff window key.
- `min_handoff_capable_staff`: minimum number of on-duty handoff-capable staff
  required during the period.

`data/special_coverage_requirements.csv`

- `rule_id`: special coverage rule key.
- `applies_when`, `day`, `period_id`: fields that determine when the rule is
  active.
- `skill`, `required_staff`: required skill and minimum on-duty coverage level.

`data/lead_continuity_windows.csv`

- `day_type`, `period_id`, `next_period_id`: adjacent transition window.
- `max_lead_delta`: maximum allowed change in lead coverage between the two
  listed periods.

`data/night_recovery_rules.csv`

- `from_day`, `to_day`: consecutive-day recovery rule.
- `late_period_id`: late period whose regular on-duty staffing counts against
  the rule.
- `morning_start_periods`: next-day morning start periods for regular templates
  that also count against the rule.
- `max_regular_staff_combined`: combined limit for the late close and next
  morning regular starts.

`data/weekly_contract_limits.csv`

- `role_id`, `contract_type`: assignment pool being controlled.
- `min_assignments`, `max_assignments`: weekly lower and upper bounds for total
  assigned staff-counts in that pool.

`data/operations_budget.csv`

- `resource`: budget key.
- `limit`: resource limit.
- `unit`: measurement unit.

`data/footfall_forecast.csv`

- Hourly customer-count context. This table explains staffing patterns, but hard
  staffing requirements come from the requirement and adjustment tables.

`data/vendor_delivery_notes.csv`

- Vendor delivery context. This table provides background information, while
  hard staffing increments are carried by the demand-adjustment data.

## Business Rules

For each day and operating period, staffing needs start from the base
requirement for that day type. Any applicable delivery, promotion, or
specific-day adjustment is then added. The resulting requirements for total
staff, cashier coverage, stock coverage, and lead coverage must all be met by
staff who are on duty in that period.

A shift template covers consecutive operating periods beginning at its start
period. If the shift extends beyond the last period of the day, it wraps around
midnight.

Each on-duty staff member contributes skill coverage according to the role-skill
coverage table. Because a role may contribute to more than one skill, the model
can use role coverage flexibly when the data allow it.

A shift template can be used on a day only if it is available for that day type.
If it is not available, no staff may be assigned to it. If it is available, the
assigned staff count must stay within the daily cap for that template.

Handoff windows require a minimum number of on-duty staff from templates that
are marked as handoff-capable. These requirements ensure that important shift
transitions and operational changeovers have enough qualified support.

Special coverage requirements add extra skill needs in selected periods. When a
special rule applies, only staff whose roles contribute to the required skill can
satisfy that requirement.

Lead continuity rules limit how much lead coverage may change between selected
adjacent periods. This keeps supervisory coverage stable during important
transition windows.

Night-recovery rules protect the regular workforce after demanding late shifts.
For each affected pair of days, the schedule must jointly consider regular staff
on duty in the late period and regular templates that start the following
morning. Their combined count must remain within the published limit.

Weekly contract rules set lower and upper bounds on the total number of
assignments by role and contract type across the week.

The weekly labor cost must stay within the labor budget. Relief templates may be
used for short peaks, but relief assignments cannot exceed the configured share
of total staff assignments.

The submitted schedule should be the lowest-cost feasible weekly staffing plan.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,day,template_id,staff_count
assign,MON,CASH_06_8H,4
assign,MON,LEAD_14_8H,1
```

Each `staff_count` is a nonnegative whole number of people assigned to that
template on that day. Rows with zero counts are allowed, but are not required.
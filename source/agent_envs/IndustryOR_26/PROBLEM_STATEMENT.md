# Problem Statement

## Industrial Context

HarborMart is a 24-hour convenience store with heavy morning deliveries, lunch
traffic, evening commuter peaks, and overnight safety requirements. The original
seed problem asks how many salespeople should start at fixed times and work
continuous eight-hour shifts to cover six four-hour demand intervals. This task
keeps the same core idea: choose shift starts so that every operating period is
covered.

The expanded planning packet is less tidy than the seed. Staffing requirements
come from a base day-type table plus delivery and promotion adjustments. Shift
templates carry roles, costs, start periods, and durations. A role may satisfy
more than one skill requirement according to the skill-coverage table.
Additional operating policies now connect parts of the week that a simple
period-by-period cover model would miss: refrigerated deliveries need certified
receiving coverage, lead coverage must stay stable through selected transition
windows, heavy late closes limit the next morning's regular starts, and weekly
role/contract pools must remain inside negotiated bands.

A compact model should count how many people are assigned to each day-template
combination and use a coverage matrix over periods and skills.

## Planning Decisions

For each calendar day and shift template, decide the number of staff assigned.

The objective is to minimize total weekly labor cost while satisfying all public
coverage, availability, handoff, relief-share, and budget rules.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `integer_tolerance`: evaluator tolerances.
- `relief_share_cap`: maximum share of total assigned staff-counts that can use
  relief templates.
- `solution_columns`: exact required solution schema.

`data/calendar.csv`

- `day`: day key.
- `day_index`: chronological order.
- `day_type`: requirement class used in base requirements and template
  availability.
- `is_delivery_day`, `is_promo_day`: flags used by adjustment rows.
- `business_note`: context.

`data/time_periods.csv`

- `period_id`: two-hour operating period key.
- `period_index`: chronological order from midnight.
- `start_hour`, `end_hour`: period boundary.
- `seed_window`: original seed interval context.

`data/base_staffing_requirements.csv`

- `day_type`, `period_id`: base requirement key.
- `total_required`: minimum total staff on duty.
- `cashier_required`, `stock_required`, `lead_required`: skill-specific minimum
  coverage.

`data/demand_adjustments.csv`

- adjustment rows activated by `calendar.csv` flags or by a specific day.
- `total_add`, `cashier_add`, `stock_add`, `lead_add`: increments added to the
  base requirement for the listed period.

`data/shift_templates.csv`

- `template_id`: shift template key.
- `role_id`: role worked by the assigned staff.
- `start_period_id`: first covered period.
- `duration_periods`: number of consecutive two-hour periods covered.
- `shift_family`: template family.
- `contract_type`: `REGULAR` or `RELIEF`.
- `cost_per_staff`: cost for one staff member assigned to the template.
- `handoff_capable`: `1` if the template can satisfy handoff requirements.
- `template_note`: context.

Templates wrap around midnight when their duration extends past the last period.

`data/role_skill_coverage.csv`

- `role_id`, `skill`: coverage key.
- `coverage_units`: how much one on-duty staff member in the role contributes
  to the listed skill. For example, a lead can cover the lead requirement and
  also work a register when needed. Special skills such as cold-chain receiving
  use the same table.

`data/template_availability.csv`

- `day_type`, `template_id`: availability key.
- `allowed`: `1` if the template may be used for that day type.
- `max_staff_count`: maximum staff count for that template on one day of that
  type.

`data/handoff_windows.csv`

- `day_type`, `period_id`: handoff window key.
- `min_handoff_capable_staff`: required number of on-duty handoff-capable staff.

`data/special_coverage_requirements.csv`

- `rule_id`: special coverage rule key.
- `applies_when`, `day`, `period_id`: activation fields using the same day
  flags and specific-day logic as demand adjustments.
- `skill`, `required_staff`: skill and minimum on-duty coverage for the rule.

`data/lead_continuity_windows.csv`

- `day_type`, `period_id`, `next_period_id`: adjacent transition window.
- `max_lead_delta`: largest allowed absolute change in lead coverage between
  the two listed periods.

`data/night_recovery_rules.csv`

- `from_day`, `to_day`: consecutive-day recovery rule.
- `late_period_id`: late period whose regular on-duty staffing counts against
  the rule.
- `morning_start_periods`: pipe-separated start periods for next-day regular
  templates that also count against the rule.
- `max_regular_staff_combined`: combined limit for the late close and next
  morning regular starts.

`data/weekly_contract_limits.csv`

- `role_id`, `contract_type`: assignment pool being controlled.
- `min_assignments`, `max_assignments`: weekly lower and upper bounds for the
  total number of assigned staff-counts in that pool.

`data/operations_budget.csv`

- `resource`: budget key.
- `limit`: resource limit.
- `unit`: measurement unit.

`data/footfall_forecast.csv`

- hourly customer-count context. This table helps explain the staffing pattern,
  but staffing requirements are defined by the requirement and adjustment
  tables.

`data/vendor_delivery_notes.csv`

- vendor delivery context. This table is useful background; hard staffing
  increments are carried by `data/demand_adjustments.csv`.

## Business Rules

For each day and period, begin with the requirement row for that day's
`day_type`. Add every demand-adjustment row that applies to the day and period.
The resulting total, cashier, stock, and lead requirements must all be met by
on-duty templates.

A template is on duty for `duration_periods` consecutive periods beginning at
`start_period_id`, wrapping around midnight if needed. Role skill contributions
come from `role_skill_coverage.csv`.

For each day-template pair, the staff count must be zero if the template is not
allowed for that day type, and must not exceed the availability cap otherwise.
Handoff windows require enough on-duty staff from templates marked
`handoff_capable = 1`.

Special coverage requirements are additional skill requirements. A row applies
according to its activation fields, and only on-duty templates whose roles
contribute to that skill can satisfy it.

Lead continuity rows limit the absolute change in lead coverage between the two
listed periods on days with the matching day type.

Night-recovery rows protect the shared regular workforce after late closes. For
each listed pair of days, combine regular staff on duty in the late period with
regular templates that start the next morning in the listed start periods; the
sum must not exceed the published limit.

Weekly contract rows bound the total assigned staff-counts for each listed role
and contract type across the full week.

The weekly labor cost must not exceed the labor budget. Relief templates are
allowed for short peaks, but the total number of relief assignments may not
exceed the share cap in `data/config.json`.

Submit the feasible weekly staffing plan with the lowest total labor cost.

Labor-pool rules: submit each assignment by `labor_pool_id`. Public files `labor_pools.csv`, `pool_template_eligibility.csv`, and `pool_daily_availability.csv` define pool costs, partial skill productivity, template eligibility, daily pool availability, weekly pool bands, and cross-day recovery interactions.

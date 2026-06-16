# Problem Statement

You are an optimization agent helping HarborMart schedule frontline staff for a
24-hour convenience store.

## Industrial Context

HarborMart operates around the clock. Staffing needs vary across the week because
of morning deliveries, lunch traffic, evening commuter peaks, overnight safety
requirements, promotions, and vendor activity.

The store uses predefined shift templates. Each template has a role, start time,
duration, cost, contract type, and operating purpose. Some roles can cover
multiple skills. For example, a lead may contribute to lead coverage while also
supporting cashier work when needed. Special skills, such as refrigerated
receiving coverage, are handled through the same skill-coverage logic.

The planning team must decide how many staff members to assign to each shift
template on each day. The schedule should meet customer-facing coverage,
stocking, lead, handoff, special-coverage, and recovery requirements while
minimizing total weekly labor cost.

## Planning Decisions

For each day and shift template, choose the number of staff assigned.

The plan should use a compact staffing model that counts assignments by
day-template combination and evaluates whether those assignments provide enough
coverage for every operating period and required skill.

The objective is to build a feasible weekly schedule with the lowest total labor
cost while satisfying coverage, availability, handoff, continuity, relief-share,
contract-pool, recovery, and budget requirements.

## Data Dictionary

`data/config.json`

- `solver_mip_gap`: required SCIP MIP gap.
- `feasibility_tolerance`, `integer_tolerance`: evaluator tolerances.
- `relief_share_cap`: maximum share of assignments that may use relief
  templates.
- `solution_columns`: exact required solution schema.

`data/calendar.csv`

- `day`: day key.
- `day_index`: chronological order.
- `day_type`: requirement class used for staffing requirements and template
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
- `cashier_required`, `stock_required`, `lead_required`: minimum required
  coverage by skill.

`data/demand_adjustments.csv`

- Additional staffing adjustments that apply to specific days, delivery days,
  promotion days, or other activated conditions.
- `total_add`, `cashier_add`, `stock_add`, `lead_add`: increments added to the
  base staffing requirement for the relevant period.

`data/shift_templates.csv`

- `template_id`: shift template key.
- `role_id`: role worked by staff assigned to the template.
- `start_period_id`: first covered operating period.
- `duration_periods`: number of consecutive two-hour periods covered.
- `shift_family`: template family.
- `contract_type`: regular or relief staffing type.
- `cost_per_staff`: labor cost for one staff member assigned to the template.
- `handoff_capable`: whether the template can satisfy handoff requirements.
- `template_note`: operating context.

Templates may wrap around midnight when their duration extends beyond the final
period of the day.

`data/role_skill_coverage.csv`

- `role_id`, `skill`: role-skill coverage key.
- `coverage_units`: amount of coverage one on-duty staff member in that role
  contributes to the listed skill.

`data/template_availability.csv`

- `day_type`, `template_id`: template availability key.
- `allowed`: whether the template may be used for that day type.
- `max_staff_count`: maximum number of staff who may be assigned to that
  template on one day of that type.

`data/handoff_windows.csv`

- `day_type`, `period_id`: handoff window key.
- `min_handoff_capable_staff`: minimum number of on-duty handoff-capable staff
  required during the period.

`data/special_coverage_requirements.csv`

- Additional skill-coverage requirements, activated by day flags or specific
  days.
- These rules are used for requirements such as certified receiving coverage or
  other operationally specific staffing needs.

`data/lead_continuity_windows.csv`

- Adjacent-period transition rules for lead coverage.
- These rows limit how sharply lead coverage may change between selected
  periods.

`data/night_recovery_rules.csv`

- Cross-day recovery rules that connect late-night staffing with next-morning
  regular starts.
- These rules protect the shared regular workforce after demanding late closes.

`data/weekly_contract_limits.csv`

- Weekly lower and upper bounds for assignment counts by role and contract type.

`data/operations_budget.csv`

- Weekly operating budget limits.

`data/footfall_forecast.csv`

- Customer-count context used to explain demand patterns. Hard staffing
  requirements are defined in the staffing requirement and adjustment tables.

`data/vendor_delivery_notes.csv`

- Vendor delivery context. Hard staffing increments are defined in the
  adjustment and special-coverage tables.

Additional labor-pool files may define pool-specific costs, eligibility,
partial productivity, daily availability, weekly pool bands, and cross-day
recovery interactions.

## Business Rules

For each day and operating period, staffing requirements begin with the base
requirement for that day's day type. Applicable demand adjustments are then
added for delivery days, promotion days, or specific-day conditions. The final
requirements for total staff, cashier coverage, stock coverage, and lead
coverage must all be satisfied by the staff who are on duty during that period.

A shift template covers consecutive operating periods beginning at its start
period. If the shift extends beyond the final period of the day, it continues
through midnight into the early periods of the same 24-hour operating cycle.

Staff assigned to a template provide skill coverage according to their role.
Because roles can contribute to more than one skill, the same on-duty staff
member may help satisfy multiple coverage requirements when the role-skill table
allows it.

A day-template assignment is allowed only when the template is available for
that day type. If the template is not allowed, no staff may be assigned to it.
If it is allowed, the assignment count must remain within the listed daily cap.

Handoff windows require enough on-duty staff from templates that are marked as
handoff-capable. These requirements ensure that key transition periods have
staff who can support changeovers, coordination, or shift handoffs.

Special coverage requirements add further skill needs in selected periods. When
such a rule applies, only on-duty staff whose roles contribute to the required
skill can satisfy it.

Lead continuity rules keep supervisory coverage stable through selected
adjacent-period transitions. The change in lead coverage between the two listed
periods must stay within the allowed range.

Night recovery rules limit how much regular staff capacity can be used across a
late close and the following morning. For each affected pair of days, the model
must jointly consider regular staff on duty in the late period and regular
templates that start during the specified next-morning periods.

Weekly contract limits control how many assignments may be given to each role
and contract type over the full week. These bounds represent negotiated staffing
bands and workforce-pool commitments.

The weekly labor cost must remain within the operating budget. Relief templates
may be used to cover short peaks, but relief assignments cannot exceed the
configured share of total assignments.

When labor-pool rules are active, assignments must also respect the eligible
labor pools, pool-specific productivity, daily availability, weekly pool bands,
and any cross-day recovery interactions defined in the public labor-pool files.

The submitted schedule should provide the lowest-cost feasible weekly staffing
plan.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,day,template_id,labor_pool_id,staff_count
assign,MON,CASH_06_8H,REGULAR_CORE,4
assign,MON,LEAD_14_8H,REGULAR_CORE,1
```

Each assignment row must identify the labor pool used for that staffed shift.

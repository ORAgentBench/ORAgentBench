# Agent Brief: HarborMart Weekly Staffing Templates

You are an optimization agent helping HarborMart schedule frontline staff for a
24-hour convenience store.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- days, time periods, skills, roles, and shift templates,
- all parameters read from the data files,
- integer template-count decisions by day and shift template,
- coverage constraints for total staff and required skills,
- template availability, handoff, delivery-window, relief-share, and budget
  constraints,
- cold-chain receiving coverage, lead-continuity, night-recovery, and weekly
  contract-pool constraints,
- the cost-minimization objective.

The intended efficient formulation uses integer counts for shift templates and a
coverage matrix. Avoid building a weak person-by-person assignment model unless
you can still solve it reliably within the benchmark budget.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the 24-hour convenience-store staffing problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `26`, the seventh Hard instance. The
seed asks for the fewest staff when employees start at fixed times and work
continuous eight-hour shifts.

This environment keeps that shift-covering core and expands it into a weekly
store-staffing task with:

- seven service days,
- twelve two-hour operating periods per day,
- cashier, stock, lead, and flexible-relief roles,
- skill coverage requirements derived from base demand plus delivery and promo
  adjustments,
- eight-hour shift templates plus a small number of four-hour relief templates,
- template availability limits by day type,
- handoff coverage requirements,
- special cold-chain receiving coverage during refrigerated delivery and promo
  reset windows,
- lead-continuity windows that discourage abrupt manager coverage changes,
- cross-day night-recovery rules that link a late close to the next morning's
  regular starts,
- weekly contract bands for regular role pools and relief assignments,
- labor budget and relief-share controls,
- contextual footfall and vendor notes that help explain the business setting
  but are not hard constraints.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/calendar.csv`
- `data/time_periods.csv`
- `data/base_staffing_requirements.csv`
- `data/demand_adjustments.csv`
- `data/shift_templates.csv`
- `data/role_skill_coverage.csv`
- `data/template_availability.csv`
- `data/handoff_windows.csv`
- `data/special_coverage_requirements.csv`
- `data/lead_continuity_windows.csv`
- `data/night_recovery_rules.csv`
- `data/weekly_contract_limits.csv`
- `data/operations_budget.csv`
- `data/footfall_forecast.csv`
- `data/vendor_delivery_notes.csv`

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

## Success Criteria

- Every day and template must appear in the public data.
- Staff counts must be nonnegative integers.
- A template may be used only when it is allowed for that day's day type.
- Template counts must respect day-type availability caps.
- For every day and time period, total staff coverage and each required skill
  coverage must meet the derived requirement.
- Delivery and promo adjustments must be added to base staffing requirements.
- Handoff windows must have enough handoff-capable staff on duty.
- Special coverage rows, including cold-chain receiving, must be covered by
  roles that provide that skill.
- Lead coverage changes across listed continuity windows must stay within the
  published limit.
- Listed late-close to next-morning recovery rules must respect the combined
  regular-staff limit.
- Weekly role/contract assignment totals must stay within their contract bands.
- Total weekly labor cost must not exceed the budget.
- Relief templates may not exceed the weekly relief-share cap.
- The submitted staffing plan should minimize total labor cost.

Labor-pool rules: submit each assignment by `labor_pool_id`. Public files `labor_pools.csv`, `pool_template_eligibility.csv`, and `pool_daily_availability.csv` define pool costs, partial skill productivity, template eligibility, daily pool availability, weekly pool bands, and cross-day recovery interactions.

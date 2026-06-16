# Offshore Wind Maintenance Dispatch
You are helping an offshore wind operator prepare a five-day maintenance
dispatch plan for a near-shore wind farm.

## Planning Goal

Create a five-day dispatch plan for the listed offshore wind maintenance work.
The plan must decide which weather-approved vessel route patterns to sail and
which work orders to complete on each selected vessel-day.

The operator wants the lowest total maintenance cost while meeting mandatory
work commitments, using limited technicians and spares, and exploiting
opportunistic preventive work when a turbine is already being visited.

## Work Orders

Each work order in `data/work_orders.csv` belongs to one turbine and has a
skill, work duration, technician requirement, spare-part requirement, date
window, route capability requirement, and access-weather requirement.

Mandatory work orders must be completed exactly once during their allowed date
window. Preventive work orders are optional during this five-day plan; omitting
one incurs its listed deferral penalty.

If a completed work order is finished after its due day, the plan pays the
listed daily lateness penalty for each day of delay. Work orders cannot be
scheduled before their earliest day or after their latest day.

Mandatory corrective, cable, and compliance work can also carry a daily
downtime or risk cost while the defect remains open. This cost is counted from
the first day the work order could have been handled through the day it is
completed.

## Vessel Route Patterns

Rows in `data/route_patterns.csv` are pre-screened daily route options based on
the day-ahead marine forecast. Selecting a route pattern commits that vessel
for the day and makes only the listed turbines reachable by that vessel-day.

A vessel can sail at most one route pattern per day. A work order may be
assigned to a vessel-day only when:

- the vessel has a selected pattern on that day;
- the pattern covers the work order's turbine;
- the pattern has the route capability required by the work order;
- the pattern's access score is high enough for the work order;
- the work-order date window includes that day.

The selected vessel-day must also have enough productive work hours after
travel and transfer time. When multiple work orders are performed on the same
turbine by the same vessel on the same day, the operator saves the co-visit
setup time listed in `data/config.json` for each additional work order at that
turbine.

## Vessel, Technician, And Spare Limits

Each vessel has limits in `data/vessels.csv` on technician berths and total
deck spare units. For a selected vessel-day, the assigned work must fit within
the route pattern's productive work-hour capacity, the vessel's technician
berths, and the vessel's deck spare capacity.

The file `data/vessel_sailing_limits.csv` gives each vessel's maximum number
of sailing days over the five-day planning horizon. These limits represent
crew-rest reservations, class-inspection windows, and alongside maintenance
that are not captured by a single route pattern.

The file `data/route_turnaround_rules.csv` lists specific consecutive-day route pairs that cannot be sailed by the same vessel because deck reset, control-room switching, or crew-rest requirements exceed the overnight window. The vessel table also gives a two-day fatigue limit. For every vessel and every
pair of consecutive planning days, the sum of the selected route fatigue units
may not exceed that vessel's limit. This represents crew rest, vessel
turnaround, and post-sailing maintenance limits after heavier-weather routes.

Technician availability is pooled by day and skill in
`data/technician_pool.csv`. Regular hours are included in base staffing. The
listed overtime hours may be used, but overtime contributes to the objective at
the listed cost.

Spare parts in `data/spare_inventory.csv` are checked by day and part type.
The plan may not consume more of a part type on a day than the depot can stage
for that day.

## Opportunistic Maintenance

Preventive work orders can be valuable when a vessel is already visiting the
same turbine for mandatory corrective or compliance work. If a preventive work
order is completed on the same turbine, vessel, and day as a mandatory work
order, the plan receives the listed opportunity credit for that preventive
work. Preventive work done without such a same-day anchor is allowed, but it
does not receive the credit.

Rows in `data/string_opportunity_rules.csv` describe external opportunity
windows created by cable isolation or export-string lockout. If the anchor work
order is completed on a day, other completed work on the listed collection
string and eligible task types can receive the listed same-day credit, up to
the row limit. These credits represent avoided duplicate isolations, extra
marine coordination, and repeated control-room switching.

Rows in `data/route_turnaround_rules.csv`

- `previous_pattern_id`, `next_pattern_id`: consecutive-day route transition for the same vessel.
- `min_rest_hours`: operational reset requirement that is too long for the overnight window in this instance.
- `reason`: operating explanation.

`data/string_daily_limits.csv` give the daily collection-string limits
from the control room. A string may have only the listed number of mandatory
defect work orders and total work orders on a single day, because isolation
permits, switching orders, and restoration standby are issued by string.

## Objective

The hidden evaluator first checks feasibility. Infeasible plans receive no
numeric score. Among feasible plans, lower score is better. The score includes:

- fixed cost of every selected vessel route pattern;
- lateness penalties for work completed after its due day;
- daily downtime or risk costs for open mandatory defects;
- deferral penalties for omitted preventive work;
- technician overtime cost by day and skill;
- minus any valid same-turbine and string-level opportunity credits.

The relevant cost parameters are in `data/route_patterns.csv`,
`data/work_orders.csv`, `data/technician_pool.csv`,
`data/string_opportunity_rules.csv`, and `data/config.json`.

## Data Dictionary

`data/vessels.csv`

- `vessel_id`: vessel identifier.
- `vessel_name`: planning name.
- `base_port`: departure base.
- `technician_berths`: maximum technicians carried on a sailing day.
- `deck_spare_units`: total spare units that can be staged on deck.
- `two_day_fatigue_limit`: maximum route fatigue units over any two
  consecutive days.
- `notes`: planning notes.

`data/turbines.csv`

- `turbine_id`: turbine identifier.
- `string_id`: collection-string grouping.
- `distance_nm`: nautical miles from the service base.
- `rated_mw`: turbine rating.
- `priority_zone`: operational priority group.

`data/route_patterns.csv`

- `pattern_id`: route-pattern identifier.
- `day`: planning day.
- `vessel_id`: vessel that can sail this pattern.
- `covered_turbines`: semicolon-separated turbine list reachable by the route.
- `work_hour_capacity`: productive maintenance hours available on the route.
- `route_cost`: fixed sailing cost for selecting the route.
- `capability`: `standard` or `cable`.
- `access_score`: weather/access quality score; higher scores support more
  access-sensitive work.
- `fatigue_units`: burden applied to the vessel's rolling two-day limit.
- `forecast_note`: weather/access note for planners.

`data/work_orders.csv`

- `task_id`: work-order identifier.
- `turbine_id`: turbine where the work occurs.
- `task_type`: corrective, compliance, preventive, or cable.
- `skill`: technician skill family required.
- `mandatory`: `yes` if the task must be completed in this plan.
- `earliest_day`, `due_day`, `latest_day`: allowable and preferred timing.
- `duration_hours`: productive work time before any co-visit setup saving.
- `technicians_required`: technicians needed during the work.
- `spare_type`, `spare_units`: part requirement; use `none,0` when no staged
  part is needed.
- `required_capability`: minimum route capability.
- `min_access_score`: minimum route access score needed for the work.
- `lateness_penalty_per_day`: daily penalty for completing after the due day.
- `downtime_cost_per_day`: daily open-defect cost for mandatory work.
- `deferral_penalty`: penalty if an optional preventive task is omitted.
- `opportunity_credit`: credit for preventive work anchored by mandatory work
  on the same turbine, vessel, and day.

`data/technician_pool.csv`

- `day`: planning day.
- `skill`: technician skill.
- `regular_hours`: planned regular technician-hours available.
- `overtime_hours`: extra technician-hours available.
- `overtime_cost_per_hour`: cost per overtime hour used.

`data/spare_inventory.csv`

- `day`: planning day.
- `spare_type`: staged part family.
- `available_units`: maximum units available that day.

`data/vessel_sailing_limits.csv`

- `vessel_id`: vessel identifier.
- `max_sailing_days`: maximum number of planning days the vessel may sail.
- `reason`: operational explanation.

`data/route_turnaround_rules.csv`

- `previous_pattern_id`, `next_pattern_id`: consecutive-day route transition for the same vessel.
- `min_rest_hours`: operational reset requirement that is too long for the overnight window in this instance.
- `reason`: operating explanation.

`data/string_daily_limits.csv`

- `string_id`: collection string under daily control-room limits.
- `max_mandatory_tasks_per_day`: maximum mandatory work orders on that string in one day.
- `max_total_tasks_per_day`: maximum total completed work orders on that string in one day.
- `reason`: operating explanation.

`data/string_opportunity_rules.csv`

- `rule_id`: opportunity rule identifier.
- `anchor_task_id`: work order that creates the same-day opportunity window.
- `string_id`: collection string covered by the rule.
- `eligible_task_types`: semicolon-separated task types eligible for credit.
- `credit_per_task`: credit for each eligible completed work order.
- `max_credit_tasks`: maximum number of credited work orders under the rule.
- `notes`: planning explanation.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the dispatch
  notes and how your optimization approach handles them.
- `solve.py`: the script used to create the dispatch plan.
- `solution.csv`: selected vessel route patterns and work-order assignments.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
record_type,day,vessel_id,pattern_id,task_id
```

Use `record_type=route` for selected route patterns and `record_type=work` for
performed work orders. List only routes that are actually sailed and work
orders that are actually performed. Preventive work orders may be omitted if
you choose to defer them. Route rows fill `pattern_id` and leave `task_id`
blank. Work rows fill `task_id`; `pattern_id` may be blank or may repeat the
selected route pattern for the same vessel and day.

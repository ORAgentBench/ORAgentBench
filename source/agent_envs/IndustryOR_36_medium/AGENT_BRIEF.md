# Agent Brief: Global Logistics CBD Delivery Routes

You are an optimization agent helping Global Logistics plan same-day CBD
deliveries.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- vehicles, customers, appointment options, docks, zones, and depot travel,
- routing or stop-order decisions that make each vehicle route continuous,
- assignment of every customer to exactly one vehicle and one appointment,
- arrival, waiting, service-start, and departure timing,
- time-dependent traffic periods, travel multipliers, and forbidden direct
  movements,
- vehicle capacity as a dynamic load trajectory with deliveries unloaded and
  return material picked up at customer stops,
- driver continuous-duty and required waiting-break rules,
- vehicle shift, route-duration, and route-distance duty controls,
- vehicle zone eligibility, dock capacity groups, same-vehicle escort rules,
  and route conflict rules,
- the total-distance objective.

The intended efficient approach is a mixed-integer route model over customers
and vehicles, or a careful branch-and-price/route-enumeration style heuristic
that still writes a fully checkable route schedule. Avoid treating each
customer independently; the time windows, escort rules, and route conflicts
all depend on route order.

Use `PySCIPOpt` in the task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the VRP with hard time windows from
`datasets/IndustryOR_fixedV2.jsonl`, id `36`, the tenth Hard instance. The seed
has one depot, 20 customers, at most five trucks, vehicle capacity, hard
customer time windows, fixed service times, and total-distance minimization.

This environment keeps that core and expands it into a realistic CBD delivery
operation with:

- a mixed fleet of electric box trucks, diesel box trucks, and one compact van,
- low-emission/core-zone access restrictions,
- return pickups that make vehicle load depend on the stop order rather than
  only the sum of assigned deliveries,
- time-dependent traffic controls and a few direct movement closures during CBD
  control windows,
- mandatory driver breaks on long routes, where sufficiently long customer
  waiting time can count as the break,
- vehicle-specific distance limits for battery reserve, permit, and fuel
  planning,
- customer appointment options instead of a single static time window for every
  site,
- shared dock capacity groups across buildings,
- security escort pairs that must stay on one truck in a specified order,
- co-loading conflicts between secure office freight and open retail dock
  freight,
- vehicle shift and route-duration limits.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/vehicles.csv`
- `data/vehicle_distance_limits.csv`
- `data/vehicle_stop_limits.csv`
- `data/traffic_periods.csv`
- `data/traffic_time_rules.csv`
- `data/driver_break_rules.csv`
- `data/customers.csv`
- `data/appointment_options.csv`
- `data/dock_capacity.csv`
- `data/vehicle_zone_access.csv`
- `data/escort_rules.csv`
- `data/route_pair_conflicts.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
vehicle_id,stop_sequence,customer_id,appointment_id,arrival_time,service_start_time,departure_time
TRK1,1,C02,C02_PRIMARY,823.0,825.0,915.0
```

Do not include depot rows. Every customer must appear exactly once.

## Success Criteria

- All submitted IDs must exist in the public data.
- Every route must be continuous in stop sequence order.
- Arrival times must respect traffic-period travel multipliers and direct
  movement closures.
- Vehicle capacity must be respected at departure and after every delivery /
  pickup stop.
- Long routes must include a qualifying waiting break before the continuous-duty
  threshold.
- Vehicle shift end, route-duration, route-distance limits, appointment
  windows, vehicle-type stop-count limits, and dock capacity groups must all be
  respected.
- Diesel trucks may not serve core-zone stops unless the access table allows
  it.
- Escort pairs and route conflicts must be enforced.
- The submitted plan should minimize total travel distance.

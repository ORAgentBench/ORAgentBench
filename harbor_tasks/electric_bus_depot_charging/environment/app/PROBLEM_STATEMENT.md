# Electric Bus Depot Charging

## Situation

The depot must assign scheduled service blocks to qualified buses and keep the
resulting bus duties charged while sharing six chargers, two electrical
feeders, a site import limit, and a small plug-in crew. Chargers have different
plug types, minimum stable power levels, outage windows, and aisle constraints.
Some hours are covered by a utility demand-response event. Each bus also has a
state-of-charge charging curve and a limit on the number of plug-in sessions to
avoid excessive driver moves and battery-wear events.

## Planning Goal

Create a 24-hour operating and charging plan for the listed battery-electric
buses. The plan must assign each scheduled service block to a qualified bus,
then decide which charger, if any, each bus uses in each hour and the power
drawn during that hour.

The agency wants the lowest charging, peak-demand, session-handling, and
battery-wear cost while covering every service block and keeping each assigned
bus ready to depart with a safe energy reserve.

## Time And Energy

Time is measured in integer hours from the start of the depot planning day. The
planning horizon length and charging efficiency are listed in `data/config.json`.

Each bus starts with the energy in `data/buses.csv`. Each service block in
`data/service_blocks.csv` has a route group, departure hour, return hour, and
required energy. Every service block must be assigned to exactly one bus whose
route-group qualifications include that block's route group. A bus may not be
assigned to overlapping service blocks.

Before a bus leaves for an assigned block, it must have enough energy to
complete that block and still keep its reserve. The bus may not charge while it
is away on an assigned service block.

Each bus also has a pre-trip inspection buffer in `data/buses.csv`. During the
hours immediately before a departure covered by that buffer, the bus must be
available for inspection and cannot be plugged in.

At the end of the horizon, every bus must meet its target energy in
`data/buses.csv`.

Charging power is also limited by the bus state of charge at the start of the
hour. Use `data/charging_curve.csv` to find the maximum fraction of the bus's
own maximum charge power allowed for the current state-of-charge band. The
hour's charging power must respect both this state-of-charge limit and the
charger limit.

## Charger Compatibility

Rows in `data/chargers.csv` describe the depot chargers, their plug type,
electrical feeder, aisle, stable power range, and outage window.

A bus may use a charger only when:

- the bus plug family is compatible with the charger plug type according to
  `data/plug_compatibility.csv`;
- the charger is not in outage during that hour;
- the charging power is between the charger minimum stable power and the
  smaller of the charger maximum power and the bus maximum charge power.

No charger can serve more than one bus in the same hour, and no bus can use
more than one charger in the same hour.

## Electrical, Yard, And Crew Rules

Electrical capacity is checked by hour.

- `data/feeder_capacity.csv` limits total charging power on each feeder.
- `data/site_import_limits.csv` limits the whole depot import in each listed
  interval. Demand-response rows are binding hard limits.
- `data/aisle_capacity.csv` limits how many buses may be plugged into chargers
  in the same aisle during each interval.
- `data/crew_capacity.csv` limits how many charging sessions can be started and
  finished in each interval. A session start needs one plug-in action, and a
  session ending before the horizon needs one unplug action.

## Session Rules

A charging session is a consecutive run of one or more charging hours for a bus.
If a bus is charging in hour `h` and was not charging in hour `h-1`, that is a
new session.

Each bus has a maximum number of sessions in `data/buses.csv`. The depot also
requires every started session to last at least the minimum session length in
`data/config.json`, unless the session reaches the end of the planning horizon.

## Objective

The hidden evaluator first checks feasibility. Infeasible plans receive no
numeric score. Among feasible plans, lower score is better. The score includes:

- hourly electricity purchase cost;
- a site demand charge based on the largest hourly depot import;
- a fixed handling cost for each new bus charging session;
- bus-specific battery-wear cost per delivered kWh.

The relevant cost parameters are in `data/config.json`,
`data/price_profile.csv`, and `data/buses.csv`.

## Data Dictionary

`data/buses.csv`

- `bus_id`: bus identifier.
- `route_groups`: pipe-separated route families the bus is qualified to serve.
- `battery_kwh`: usable battery capacity.
- `initial_energy_kwh`: energy at the start of the planning horizon.
- `reserve_kwh`: required energy reserve after any service block.
- `target_end_energy_kwh`: required end-of-horizon energy.
- `plug_family`: vehicle-side plug family.
- `max_charge_kw`: maximum charging power accepted by the bus.
- `max_sessions`: maximum number of charging sessions allowed.
- `prep_buffer_hours`: no-charging buffer before each departure.
- `wear_cost_per_kwh`: battery-wear cost per delivered kWh.

`data/service_blocks.csv`

- `block_id`: scheduled work block identifier.
- `route_group`: route family that must be covered by a qualified bus.
- `depart_hour`, `return_hour`: service interval. The bus is away for hours
  from departure up to, but not including, return.
- `energy_kwh`: energy consumed by the block.

`data/chargers.csv`

- `charger_id`: charger identifier.
- `plug_type`: charger-side connector type.
- `feeder_id`: electrical feeder serving the charger.
- `aisle_id`: physical depot aisle.
- `min_power_kw`, `max_power_kw`: stable charging range.
- `outage_start_hour`, `outage_end_hour`: outage interval. Use `-1,-1` when
  there is no outage.

`data/plug_compatibility.csv`

- `plug_family`: vehicle-side plug family.
- `plug_type`: charger-side connector type accepted by that family.

`data/charging_curve.csv`

- `soc_min_fraction`, `soc_max_fraction`: state-of-charge band at the start of
  the charging hour.
- `max_power_fraction`: maximum fraction of the bus maximum charge power allowed
  in that band.

`data/feeder_capacity.csv`

- `feeder_id`: electrical feeder.
- `hour_start`, `hour_end`: active half-open interval.
- `max_kw`: maximum charging power on that feeder.

`data/site_import_limits.csv`

- `limit_id`: import-limit row identifier.
- `hour_start`, `hour_end`: active half-open interval.
- `max_site_kw`: maximum total depot charging power.
- `event_type`: normal or demand-response.

`data/aisle_capacity.csv`

- `aisle_id`: depot aisle.
- `hour_start`, `hour_end`: active half-open interval.
- `max_active_buses`: maximum simultaneous plugged-in buses in that aisle.

`data/crew_capacity.csv`

- `hour_start`, `hour_end`: active half-open interval.
- `max_plugin_starts`: maximum charging sessions that may start in an hour.
- `max_unplug_finishes`: maximum charging sessions that may finish in an hour,
  excluding sessions that continue through the end of the horizon.

`data/price_profile.csv`

- `hour_start`, `hour_end`: active half-open interval.
- `energy_price_per_kwh`: electricity price for energy bought in that hour.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the depot
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the charge schedule.
- `solution.csv`: the submitted charging plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,bus_id,block_id,hour,charger_id,power_kw
assignment,EB01,BK_N1,,,
charge,EB01,,0,CH_FAST_1,120
charge,EB05,,14,CH_PANTO_1,180
```

Use one `assignment` row for every service block and one `charge` row for each
bus-hour in which the bus is plugged in and charging. Omit bus-hours with zero
charging power.

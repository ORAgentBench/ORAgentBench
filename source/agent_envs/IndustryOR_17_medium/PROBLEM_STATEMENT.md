# Problem Statement

## Industrial Context

Cascadia Emergency Networks manages resilient communications for mountain,
coastal, and urban communities. A winter storm has damaged several relay sites.
The planning team can send aircraft carrying either a heavy repair kit or a
light repair kit. Each flight carries exactly one kit to one relay site. The
storm response is split into three operating windows. Aircraft availability,
aircraft-payload compatibility, fuel staging, crew preparation, relay
accessibility, and weather quality differ by window.

The original seed problem allocated two bomb types to four key parts under
stock and fuel limits, with independent destruction probabilities and a mission
success threshold. This task keeps that probability-allocation structure and
uses it for civilian disaster recovery: allocate two repair-kit types to relay
sites to maximize the probability that enough sites recover.

## Planning Decisions

For each response period, aircraft, relay, and payload type, decide the number
of repair-kit drops.

Each drop has an independent chance of restoring that relay. If a relay receives
multiple drops, its restoration probability is:

```text
1 - product over assigned drops of
    (1 - relay-payload probability
         * period effectiveness multiplier
         * weather-scenario multiplier)
```

The mission succeeds if at least the number of relays in `data/config.json` are
restored. The objective is to maximize the scenario-weighted exact
mission-success probability while satisfying the scenario probability floors in
the public data.

## Data Dictionary

`data/config.json`

- `required_restored_relays`: minimum restored relay count for mission success.
- `solver_mip_gap`: required SCIP MIP gap when using a MIP component.
- `feasibility_tolerance`, `integer_tolerance`: evaluator tolerances.
- `solution_columns`: exact required solution schema.

`data/relays.csv`

- `relay_id`: relay key.
- `relay_name`: descriptive site name.
- `district_id`: district key for coverage requirements.
- `distance_km`: one-way distance from the air base.
- `max_total_drops`: relay safety cap across all payload types.
- `criticality_tier`, `terrain_class`: operational context.

`data/payload_types.csv`

- `payload_type`: payload key.
- `payload_name`: descriptive name.
- `loaded_km_per_liter`: outbound loaded flight efficiency.
- `empty_return_km_per_liter`: return flight efficiency after payload release.
- `fixed_fuel_liters_per_trip`: takeoff, landing, and handling fuel per trip.
- `prep_hours_per_trip`: crew preparation hours per trip.
- `handling_note`: operational context.

`data/payload_stock.csv`

- `payload_type`: payload key.
- `available_units`: maximum trips using that payload type.

`data/aircraft_fleet.csv`

- `aircraft_id`: aircraft key.
- `fuel_multiplier`: multiplier applied to base trip fuel for that aircraft.
- `prep_hours_multiplier`: multiplier applied to payload preparation hours.
- `max_total_trips`: mission-wide sortie cap for the aircraft.
- `aircraft_note`: operational context.

`data/aircraft_payload_compatibility.csv`

- `aircraft_id`, `payload_type`: compatibility key.
- `compatible`: `1` if the aircraft may carry the payload type.
- `compatibility_note`: operational reason.

`data/aircraft_period_capacity.csv`

- `period_id`, `aircraft_id`: aircraft-window key.
- `available`: `1` if the aircraft may operate in that period.
- `max_trips`, `max_fuel_liters`, `max_prep_hours`: aircraft-period limits.
- `capacity_note`: operational context.

`data/relay_aircraft_diversity.csv`

- `relay_id`: relay where repeated same-aircraft drops are restricted.
- `max_trips_per_aircraft`: maximum trips one aircraft may make to that relay
  over the full mission.
- `reason`: operational explanation.

`data/periods.csv`

- `period_id`: response-window key.
- `period_name`: descriptive window name.
- `sequence`: chronological order used for cumulative targets.
- `planning_note`: operational context.

`data/period_capacity.csv`

- `period_id`: response-window key.
- `max_trips`: maximum trips in that period.
- `fuel_liters`: period-specific fuel staging limit.
- `prep_hours`: period-specific crew-preparation limit.
- `capacity_note`: operational context.

`data/relay_period_access.csv`

- `period_id`, `relay_id`: access key.
- `accessible`: `1` if the relay can receive drops in that period.
- `max_period_drops`: maximum drops to that relay in that period.
- `effectiveness_multiplier`: multiplier applied to the relay-payload
  restoration probability for drops in that period.
- `access_note`: operational reason.

`data/weather_scenarios.csv`

- `scenario_id`: weather scenario key.
- `scenario_probability`: planning probability weight.
- `min_mission_probability`: minimum acceptable mission-success probability in
  that scenario.
- `scenario_note`: operational context.

`data/scenario_period_relay_effects.csv`

- `scenario_id`, `period_id`, `relay_id`: scenario effect key.
- `effectiveness_multiplier`: scenario multiplier applied to drops at that
  relay in that period.
- `scenario_note`: operational context.

`data/relay_payload_effectiveness.csv`

- `relay_id`, `payload_type`: effectiveness key.
- `restore_probability_per_drop`: independent restoration probability for one
  drop of that payload at that relay.

`data/relay_payload_eligibility.csv`

- `relay_id`, `payload_type`: eligibility key.
- `eligible`: `1` if that payload may be dropped at that relay, otherwise `0`.
- `eligibility_note`: operational reason.

`data/district_requirements.csv`

- `district_id`: district key.
- `min_total_drops`: minimum total drops across relays in the district.
- `min_active_relays`: minimum number of relays in the district receiving at
  least one drop.

`data/district_period_targets.csv`

- `period_id`, `district_id`: cumulative service target key.
- `min_cumulative_drops`: minimum drops delivered to the district by the end of
  that response window.
- `min_cumulative_active_relays`: minimum relays in the district with at least
  one cumulative drop by the end of that response window.
- `target_note`: operational context.

`data/operations_budget.csv`

- `resource`: budget key.
- `limit`: resource limit.
- `unit`: measurement unit.

`data/weather_risk_notes.csv`

- site-level weather context. These fields help explain the recovery setting,
  but they are not additional hard constraints unless referenced above.

`data/supplier_context.csv`

- payload procurement and staging context. Stock limits are already provided in
  `payload_stock.csv`; this table is contextual.

`data/relay_pair_interference.csv`

- shared flight-corridor caps for named relay pairs in a period.

`data/aircraft_turnaround_rules.csv`

- adjacent or duty-day combined-trip caps for aircraft across periods.

`data/historical_outage_context.csv`

- prior outage and demand context for the same relays. This table is contextual.

## Business Rules

The plan may not use more repair kits than are available. It may not exceed the
total mission fuel budget or the total crew-preparation budget, and it must
also respect the trip, fuel, and preparation capacity of each response window.
Each aircraft must be available in the assigned period, stay within its period
and mission sortie limits, and carry only compatible payloads.

For relays listed in `relay_aircraft_diversity.csv`, no single aircraft may
perform more than the listed number of trips to that relay over the full
mission. This represents redundant approach checks, roof coordination, and
resilience requirements for especially sensitive relay compounds.

Fuel for one drop equals:

```text
distance_km / loaded_km_per_liter[payload]
+ distance_km / empty_return_km_per_liter[payload]
+ fixed_fuel_liters_per_trip[payload]
```

Only eligible relay-payload pairs may receive drops. A relay may receive drops
only in response windows where it is accessible, and the relay-period maximum
must be respected. Each relay has a maximum total number of drops for safety
and airspace coordination.

Shared relay-pair flight corridors and aircraft turnaround caps must also be respected. Each district must receive enough total drops and must have enough distinct
relays actively served. The cumulative district targets in
`district_period_targets.csv` must also be satisfied by the end of each listed
response window.

Submit the feasible plan with the highest scenario-weighted exact probability
that at least the required number of relay sites are restored, while respecting
the minimum mission-probability floor for every weather scenario.

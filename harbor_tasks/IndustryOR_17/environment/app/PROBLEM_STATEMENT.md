# Problem Statement

You are an optimization agent helping Cascadia Emergency Networks plan aerial
repair-kit drops for damaged communication relay sites after a winter storm.

## Industrial Context

Cascadia Emergency Networks operates resilient communications infrastructure
serving mountain, coastal, and urban communities. After a severe winter storm,
several relay sites have been damaged and may need emergency repair-kit drops.

The response team can dispatch aircraft during three operating windows. Each
flight carries one repair kit to one relay site. Two repair-kit types are
available: heavy repair kits and light repair kits. The effectiveness of a drop
depends on the relay site, the payload type, the response window, and the
weather scenario.

Aircraft availability, aircraft-payload compatibility, fuel staging,
crew-preparation time, relay accessibility, and weather conditions vary across
the response windows. The plan must allocate available aircraft, repair kits,
fuel, and crew resources to maximize the likelihood that enough relay sites are
restored.

## Planning Decisions

For each response period, aircraft, relay site, and payload type, the planner
decides how many repair-kit drop flights to assign.

Each drop has an independent chance of restoring the relay. If a relay receives
multiple drops, the chance that the relay is restored increases, but with
diminishing returns because each drop is another independent attempt rather than
a guaranteed repair.

A mission is considered successful when at least the required number of relay
sites are restored. The plan should maximize the weather-scenario-weighted
probability of mission success, while also meeting the minimum acceptable
mission-success probability required in every weather scenario.

## Data Dictionary

`data/config.json`

- `required_restored_relays`: minimum number of relay sites that must be restored
  for the mission to be considered successful.
- `solver_mip_gap`: required SCIP MIP gap when using a MIP component.
- `feasibility_tolerance`, `integer_tolerance`: evaluator tolerances.
- `solution_columns`: exact required solution schema.

`data/relays.csv`

- `relay_id`: relay site identifier.
- `relay_name`: descriptive site name.
- `district_id`: district used for coverage requirements.
- `distance_km`: one-way distance from the air base.
- `max_total_drops`: maximum number of drops allowed at the relay for safety and
  airspace coordination.
- `criticality_tier`, `terrain_class`: operational context.

`data/payload_types.csv`

- `payload_type`: repair-kit type.
- `payload_name`: descriptive payload name.
- `loaded_km_per_liter`: outbound fuel efficiency when carrying the payload.
- `empty_return_km_per_liter`: return fuel efficiency after the payload has been
  dropped.
- `fixed_fuel_liters_per_trip`: fixed fuel required for takeoff, landing, and
  handling.
- `prep_hours_per_trip`: crew-preparation time required for one trip.
- `handling_note`: operational context.

`data/payload_stock.csv`

- `payload_type`: repair-kit type.
- `available_units`: maximum number of trips that can use that payload type.

`data/aircraft_fleet.csv`

- `aircraft_id`: aircraft identifier.
- `fuel_multiplier`: aircraft-specific multiplier applied to base trip fuel.
- `prep_hours_multiplier`: aircraft-specific multiplier applied to payload
  preparation time.
- `max_total_trips`: mission-wide sortie limit for the aircraft.
- `aircraft_note`: operational context.

`data/aircraft_payload_compatibility.csv`

- `aircraft_id`, `payload_type`: aircraft-payload compatibility key.
- `compatible`: indicates whether the aircraft may carry the payload type.
- `compatibility_note`: operational reason.

`data/aircraft_period_capacity.csv`

- `period_id`, `aircraft_id`: aircraft-window key.
- `available`: indicates whether the aircraft may operate in that response
  period.
- `max_trips`, `max_fuel_liters`, `max_prep_hours`: aircraft-period operating
  limits.
- `capacity_note`: operational context.

`data/periods.csv`

- `period_id`: response-window identifier.
- `period_name`: descriptive response-window name.
- `sequence`: chronological order used for cumulative service targets.
- `planning_note`: operational context.

`data/period_capacity.csv`

- `period_id`: response-window identifier.
- `max_trips`: total trip limit for the period.
- `fuel_liters`: fuel staged for the period.
- `prep_hours`: crew-preparation capacity for the period.
- `capacity_note`: operational context.

`data/relay_period_access.csv`

- `period_id`, `relay_id`: relay-period access key.
- `accessible`: indicates whether the relay can receive drops in that period.
- `max_period_drops`: maximum drops allowed at that relay during that period.
- `effectiveness_multiplier`: response-window multiplier applied to drop
  effectiveness.
- `access_note`: operational reason.

`data/weather_scenarios.csv`

- `scenario_id`: weather scenario identifier.
- `scenario_probability`: planning weight for the scenario.
- `min_mission_probability`: minimum acceptable mission-success probability for
  the scenario.
- `scenario_note`: operational context.

`data/scenario_period_relay_effects.csv`

- `scenario_id`, `period_id`, `relay_id`: scenario-specific effectiveness key.
- `effectiveness_multiplier`: weather-scenario multiplier applied to drops at
  that relay in that period.
- `scenario_note`: operational context.

`data/relay_payload_effectiveness.csv`

- `relay_id`, `payload_type`: relay-payload effectiveness key.
- `restore_probability_per_drop`: base probability that one drop of the payload
  restores the relay.

`data/relay_payload_eligibility.csv`

- `relay_id`, `payload_type`: relay-payload eligibility key.
- `eligible`: indicates whether the payload may be dropped at that relay.
- `eligibility_note`: operational reason.

`data/district_requirements.csv`

- `district_id`: district identifier.
- `min_total_drops`: minimum total drops required across relays in the district.
- `min_active_relays`: minimum number of distinct relays in the district that
  must receive at least one drop.

`data/district_period_targets.csv`

- `period_id`, `district_id`: cumulative district target key.
- `min_cumulative_drops`: minimum drops that must be delivered to the district
  by the end of the response window.
- `min_cumulative_active_relays`: minimum number of district relays that must
  have received at least one cumulative drop by the end of the response window.
- `target_note`: operational context.

`data/operations_budget.csv`

- `resource`: mission-level operating resource.
- `limit`: resource limit.
- `unit`: measurement unit.

`data/weather_risk_notes.csv`

- Site-level weather context. These notes explain the recovery setting but do
  not add hard constraints unless referenced by the operational data above.

`data/supplier_context.csv`

- Payload procurement and staging context. Payload stock limits are already
  provided in `payload_stock.csv`.

`data/historical_outage_context.csv`

- Prior outage and demand context for the relay sites. This table is contextual.

## Business Rules

The plan cannot use more heavy or light repair kits than are available. It must
also stay within the mission-wide limits for fuel and crew-preparation time.

Each response window has its own limits on total trips, fuel, and preparation
hours. Aircraft assigned to a response window must be available in that window
and must stay within their period-specific trip, fuel, and preparation limits.

Each aircraft also has a mission-wide sortie limit. An aircraft may carry only
payload types that are compatible with that aircraft.

Fuel use depends on the round trip to the relay site, the payload's loaded and
empty-return fuel efficiency, the payload's fixed trip fuel requirement, and the
aircraft's fuel multiplier. Crew-preparation time depends on the payload's
preparation requirement and the aircraft's preparation multiplier.

A repair-kit drop is allowed only when the relay-payload pair is eligible. A
relay may receive drops only during response windows in which it is accessible.
Relay-period drop limits and relay-wide safety caps must be respected.

District coverage requirements must also be satisfied. Each district must
receive enough total drops and must have enough distinct relay sites actively
served. Cumulative district targets require specified service levels to be
reached by the end of certain response windows.

The submitted plan should maximize the scenario-weighted probability that at
least the required number of relay sites are restored. At the same time, it must
satisfy the minimum mission-success probability required under every weather
scenario.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,period,aircraft,relay,payload_type,trips
drop,P1,CARGO_HAWK,R_NORTH_PASS,HEAVY_REPAIR,2
drop,P2,SWIFT_MEDIC,R_NORTH_PASS,LIGHT_REPAIR,1
```

Each `trips` value is a whole number of one-payload flights. Rows with zero
trips are allowed, but are not required.
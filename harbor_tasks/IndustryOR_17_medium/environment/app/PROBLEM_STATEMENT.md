# Problem Statement

You are an optimization agent helping Cascadia Emergency Networks plan aerial
repair-kit drops for damaged communication relay sites after a winter storm.

## Industrial Context

Cascadia Emergency Networks operates resilient communication infrastructure for
mountain, coastal, and urban communities. After a severe winter storm, several
relay sites have been damaged and require emergency aerial support.

The response team can dispatch aircraft across three operating windows. Each
flight carries exactly one repair kit to one relay site. Two repair-kit types
are available: heavy repair kits and light repair kits. The effectiveness of a
drop depends on the relay site, payload type, operating window, and weather
scenario.

Operational conditions vary by response window. Aircraft availability, payload
compatibility, fuel staging, crew-preparation capacity, relay accessibility, and
weather quality must all be considered when building the plan.

The goal is to allocate aircraft trips and repair kits so that the overall
probability of restoring enough relay sites is as high as possible, while
respecting safety, fuel, crew, district coverage, aircraft, and weather-risk
requirements.

## Planning Decisions

For each response period, aircraft, relay site, and payload type, the planner
decides how many repair-kit drop flights to perform.

Each drop is an independent attempt to restore a relay. Multiple drops to the
same relay can improve the chance of restoration, but they do not guarantee
success. The restoration probability for a relay depends on the base
relay-payload effectiveness, the response-window effectiveness, and the
weather-scenario adjustment.

A mission is considered successful if at least the required number of relay
sites are restored. The plan should maximize the scenario-weighted probability
of mission success while also meeting the minimum mission-success probability
required for each weather scenario.

## Data Dictionary

`data/config.json`

- `required_restored_relays`: minimum number of relay sites that must be restored
  for mission success.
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
  released.
- `fixed_fuel_liters_per_trip`: fixed fuel required for takeoff, landing, and
  handling.
- `prep_hours_per_trip`: crew-preparation time required for one trip.
- `handling_note`: operational context.

`data/payload_stock.csv`

- `payload_type`: repair-kit type.
- `available_units`: maximum number of trips that may use that payload type.

`data/aircraft_fleet.csv`

- `aircraft_id`: aircraft identifier.
- `fuel_multiplier`: aircraft-specific multiplier applied to trip fuel.
- `prep_hours_multiplier`: aircraft-specific multiplier applied to payload
  preparation hours.
- `max_total_trips`: mission-wide sortie limit for the aircraft.
- `aircraft_note`: operational context.

`data/aircraft_payload_compatibility.csv`

- `aircraft_id`, `payload_type`: aircraft-payload compatibility key.
- `compatible`: indicates whether the aircraft may carry the payload type.
- `compatibility_note`: operational reason.

`data/aircraft_period_capacity.csv`

- `period_id`, `aircraft_id`: aircraft-window key.
- `available`: indicates whether the aircraft may operate in the response
  period.
- `max_trips`, `max_fuel_liters`, `max_prep_hours`: aircraft-period operating
  limits.
- `capacity_note`: operational context.

`data/relay_aircraft_diversity.csv`

- `relay_id`: relay where repeated same-aircraft drops are restricted.
- `max_trips_per_aircraft`: maximum number of trips one aircraft may make to the
  relay over the full mission.
- `reason`: operational explanation.

`data/periods.csv`

- `period_id`: response-window identifier.
- `period_name`: descriptive response-window name.
- `sequence`: chronological order used for cumulative targets.
- `planning_note`: operational context.

`data/period_capacity.csv`

- `period_id`: response-window identifier.
- `max_trips`: total trip limit for the response period.
- `fuel_liters`: fuel staged for the response period.
- `prep_hours`: crew-preparation capacity for the response period.
- `capacity_note`: operational context.

`data/relay_period_access.csv`

- `period_id`, `relay_id`: relay-period access key.
- `accessible`: indicates whether the relay can receive drops in that response
  period.
- `max_period_drops`: maximum drops allowed at that relay in that period.
- `effectiveness_multiplier`: period-specific adjustment to drop effectiveness.
- `access_note`: operational reason.

`data/weather_scenarios.csv`

- `scenario_id`: weather scenario identifier.
- `scenario_probability`: planning weight for the scenario.
- `min_mission_probability`: minimum acceptable mission-success probability in
  that scenario.
- `scenario_note`: operational context.

`data/scenario_period_relay_effects.csv`

- `scenario_id`, `period_id`, `relay_id`: scenario-specific effectiveness key.
- `effectiveness_multiplier`: weather-scenario adjustment applied to drops at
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

- Site-level weather context. These notes explain operating conditions but do
  not add hard constraints unless referenced by the operational data above.

`data/supplier_context.csv`

- Payload procurement and staging context. Payload stock limits are already
  provided in `payload_stock.csv`.

`data/relay_pair_interference.csv`

- Shared flight-corridor caps for named relay pairs in a response period.

`data/aircraft_turnaround_rules.csv`

- Adjacent-period or duty-day combined-trip caps for aircraft.

`data/historical_outage_context.csv`

- Prior outage and demand context for the relay sites. This table is contextual.

## Business Rules

The plan cannot use more repair kits than are available. It must also remain
within the mission-wide fuel and crew-preparation budgets.

Each response period has its own limits on total trips, fuel, and preparation
hours. Aircraft assigned to a period must be available in that period and must
stay within their period-specific trip, fuel, and preparation limits.

Each aircraft also has a mission-wide sortie limit. Aircraft may carry only
payload types that are compatible with them.

Fuel use for a drop depends on the distance to the relay, the payload's loaded
outbound fuel efficiency, the payload's empty-return fuel efficiency, the fixed
fuel required for the trip, and the aircraft's fuel multiplier. Crew-preparation
use depends on the payload preparation requirement and the aircraft preparation
multiplier.

A repair-kit drop is allowed only when the relay-payload pair is eligible. A
relay may receive drops only in response periods when it is accessible.
Relay-period drop limits and relay-wide safety caps must be respected.

For relays with aircraft-diversity requirements, no single aircraft may perform
more than the allowed number of trips to that relay over the full mission. This
reflects redundant approach checks, roof coordination, and resilience needs at
sensitive relay compounds.

Shared relay-pair flight-corridor limits must be respected when two relay sites
compete for the same constrained approach corridor in a response period.

Aircraft turnaround rules must also be respected, including adjacent-period or
duty-day combined-trip limits that restrict how many trips an aircraft can
safely perform across related operating windows.

District coverage requirements ensure that repair activity is not concentrated
only in a few locations. Each district must receive enough total drops and must
have enough distinct relay sites actively served.

Cumulative district targets require specified service levels to be reached by
the end of selected response windows.

The submitted plan should provide the highest feasible scenario-weighted
probability that at least the required number of relay sites are restored, while
meeting the minimum mission-success probability floor for every weather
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

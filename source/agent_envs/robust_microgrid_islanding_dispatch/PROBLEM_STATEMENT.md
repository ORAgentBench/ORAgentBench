# Robust Microgrid Islanding Dispatch

An industrial energy park must schedule its microgrid for the next day. The
park has dispatchable generators, photovoltaic and wind forecasts, stationary
batteries, two bidirectional EV clusters, flexible process load, and a grid
connection whose capacity may be reduced or unavailable during storm-related
islanding events.

The operator wants a scenario policy that keeps the park served across all
listed stress scenarios while controlling expected cost and tail risk. Generator
commitment is chosen before the scenario is known and therefore must be the
same for every scenario. Dispatch, charging, discharging, demand response,
renewable curtailment, emergency load shedding, and reserve allocation may
adapt to the scenario.

## Planning Goal

Minimize the risk-adjusted daily operating cost. Costs include generator
startup and no-load operation, generator fuel, grid imports, battery and EV
cycling, demand-response discomfort, renewable curtailment, emergency critical
load shedding, and a tail-risk surcharge on high-cost scenarios.

## Operating Rules

The submitted policy must balance power in every scenario and hour after
accounting for renewable production, grid imports, generator dispatch, storage
discharge, EV discharge, storage and EV charging, flexible-load curtailment,
demand-response rebound, and emergency load shedding.

Generators must respect their operating ranges when committed, be off when not
committed, and follow hourly ramp limits. Startups and shutdowns implied by the
commitment pattern must respect each unit's minimum up and down times. The
generator commitment pattern is a here-and-now decision and must not differ
between scenarios.

Stationary batteries and EV clusters must follow state-of-charge accounting.
Charging and discharging cannot occur at the same time for the same asset and
hour. Each stationary battery must stay within its energy limits and end the
day at or above its initial energy. Each EV cluster can exchange power only
while connected, with scenario-specific availability derates, and must meet its
departure energy target in every scenario.

PV and wind generation are limited by scenario-adjusted available production.
Any unused available renewable energy should be reported as curtailment. Grid
imports are limited by the hourly grid table and the scenario-hour stress table.
During islanded hours, grid imports must be zero.

The operator may curtail flexible process load within the hourly limits. A
portion of each curtailment rebounds later in the day and becomes additional
load at the listed rebound hour. Flexible load cannot be curtailed in too many
consecutive hours and has a daily energy limit.

Every scenario-hour has an upward reserve requirement. Reserve may come from
unused generator headroom, stationary batteries, and connected EV clusters.
During islanding, a minimum amount of reserve and grid-forming support must be
available from committed synchronous generators and grid-forming batteries.

Emergency shedding of critical load is allowed only as a last resort. It is
strictly capped by the scenario-hour table and carries a very large penalty.
Scenario emissions must remain within the daily cap.

## Data Dictionary

- `config.json`: risk settings, cost weights, demand-response limits, and
  stability requirements.
- `time_periods.csv`: base electric load and tariff by hour.
- `generators.csv`: generator capacities, ramping, commitment costs, emissions,
  and minimum up/down requirements.
- `storage_units.csv`: stationary battery power, energy, efficiency, reserve,
  and grid-forming attributes.
- `ev_clusters.csv`: EV availability windows, energy targets, power limits, and
  degradation costs.
- `renewable_forecast.csv`: base PV and wind availability.
- `grid_limits.csv`: base hourly grid-import capacity.
- `demand_response.csv`: flexible-load curtailment capacity, rebound timing,
  rebound fraction, and discomfort cost.
- `scenarios.csv`: scenario probabilities and high-level stress labels.
- `scenario_hourly.csv`: scenario-hour load multipliers, renewable multipliers,
  grid derates, islanding flags, reserve requirements, EV availability derates,
  and emergency shedding caps.

## Submission Schema

Create `submissions/solution.csv` with exactly these columns:

```csv
row_type,scenario_id,hour,asset_id,commit,power_kw,charge_kw,discharge_kw,soc_kwh,curtail_kw,shed_kw,reserve_kw
```

Required rows are `generator`, `storage`, `ev_cluster`, `grid`, `renewable`,
`demand_response`, and `load_shed` as described in `AGENT_BRIEF.md`. The policy
must include every required row for every scenario and hour.

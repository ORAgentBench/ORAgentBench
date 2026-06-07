# Agent Brief: Green Port Berth Planning

You are helping a container terminal prepare tomorrow's quayside plan. The
terminal must decide when each vessel starts service, which berth it uses, how
many quay cranes work it, and whether it connects to shore power.

# Problem Statement

## Situation

The terminal has five berths, three shore-power connectors, limited quay cranes,
yard blocks that can become overloaded by refrigerated containers, tide-window
requirements for deep-draft vessels, safety separation rules for hazardous
cargo, and hourly tug/channel limits on vessel starts and departures. Several
shipping services also have decarbonization commitments that require a minimum
number of shore-power calls and limit total late departure hours.

The port wants a plan that is operationally usable: compatible berths, no
overlapping berth occupancy, no overuse of quay cranes or shore-power
connectors, no yard-block overloads, respected tide and tug windows, proper
hazard separation, and service commitments met at a low total operating and
emissions cost.

## Planning Goal

Create a one-day quayside plan for the listed container vessels. Each vessel
must be assigned to one compatible berth, one service start hour, one allowed
quay-crane count, and either diesel hoteling or a compatible shore-power
connector.

The terminal wants low waiting, handling, power, emissions, and delay cost while
keeping the plan physically executable for marine operations, yard operations,
and service-level commitments.

## Time And Service

Time is measured in integer hours from the beginning of the planning horizon.
The planning horizon length is given in `data/config.json`.

Each vessel has an estimated arrival hour and a due departure hour. A submitted
start hour may not be earlier than the vessel arrival hour. The service duration
for each allowed quay-crane count is listed in `data/handling_options.csv`.
During every hour from service start up to, but not including, service end, the
vessel occupies its berth, its quay cranes, its yard-block load, and any
assigned shore-power connector.

The service is not operationally uniform. Use
`data/handling_stage_patterns.csv` to interpret the discharge,
reefer/restow, and export-load phases for the selected service duration. The
phase profile affects yard-block move intensity, reefer pressure, and adjacent
crane interference during each occupied hour.

## Berth And Vessel Compatibility

Every vessel must use a berth listed in `data/berths.csv`.

For a berth assignment to be acceptable:

- the berth must be long enough for the vessel;
- the berth must have enough draft clearance for the vessel;
- no two vessels may occupy the same berth during the same service hour.

The berth position index is also used for preference cost and for separation
rules. Assigning a vessel away from its preferred berth position is allowed, but
it contributes to the score.

## Quay-Crane Rules

The allowed quay-crane counts and service durations are listed per vessel in
`data/handling_options.csv`. Do not invent other crane counts.

Crane capacity is enforced by pool and hour using
`data/crane_pool_capacity.csv`. Rows whose `pool_id` is `GLOBAL` apply across
all berths. Other pool rows apply only to berths whose `crane_pool` in
`data/berths.csv` matches that pool.

Quay cranes also have rail-movement and adjacent-boom restrictions:

- rows in `data/crane_reposition_buffers.csv` define minimum setup time when a
  high-crane service at one berth is followed by a high-crane service at
  another berth on the same rail segment;
- rows in `data/adjacent_crane_interference.csv` limit simultaneous crane
  interference units for adjacent berth pairs. Interference units are the
  selected crane count adjusted by the active handling phase's interference
  factor.

## Shore-Power Rules

Rows in `data/ops_connectors.csv` define the shore-power connectors, the berths
they can reach, their maximum power, and any maintenance outage window.

A vessel may use `power_mode = shore_power` only if:

- the vessel is shore-power capable;
- the selected connector can reach the selected berth;
- the vessel's hoteling power demand does not exceed the connector rating;
- the connector is not in outage during any occupied service hour;
- no other vessel is using the same connector during any occupied service hour;
- after a vessel disconnects, the connector needs the listed switch buffer
  before it can be safely energized for another vessel.

If `power_mode = diesel`, the `ops_connector` field must be blank.

## Tide, Tug, And Safety Rules

Some deep-draft vessels have start windows in `data/tide_windows.csv`. A vessel
with rows in that table must start within at least one of its listed windows.

The terminal also has tug and channel limits in `data/tug_windows.csv`. Count a
vessel start in the window containing its start hour and count a vessel
departure in the window containing its service end hour. The counts must stay
within the window limits.

Rows in `data/separation_rules.csv` identify vessel pairs that cannot be too
close while both are berthed. If two listed vessels overlap in time, the
difference between their berth position indices must be at least the listed
minimum gap.

## Yard-Block Rules

Each berth feeds one yard block. For every hour, refrigerated-plug load and
container-move intensity in each yard block must stay within
`data/yard_block_capacity.csv`.

For move intensity, spread the vessel's total container moves evenly over its
active handling phases according to `data/handling_stage_patterns.csv` rather
than evenly over the full stay. Reefer pressure also follows the active phase's
listed multiplier.

## Service Commitments

Rows in `data/service_commitments.csv` define service-level commitments. For
each service:

- the number of vessels using shore power must be at least
  `min_shore_power_vessels`;
- the sum of late departure hours over vessels in the service must be no more
  than `max_total_delay_hours`.

Late departure hours are counted only when service end is later than the due
departure hour.

## Objective

The hidden evaluator first checks feasibility. Infeasible plans receive no
numeric score. Among feasible plans, lower score is better. The score includes:

- arrival waiting cost;
- late departure cost;
- handling cost from the selected service option;
- quay-crane energy cost;
- berth-preference deviation cost;
- diesel fuel and carbon-tax cost for diesel hoteling;
- electricity and hookup cost for shore-power hoteling.

Cost weights are in `data/config.json`; vessel-specific diesel and power data
are in `data/vessels.csv`.

## Data Dictionary

`data/vessels.csv`

- `vessel_id`: vessel identifier.
- `service`: shipping service or alliance.
- `eta_hour`, `due_hour`: estimated arrival and target departure.
- `length_m`, `draft_m`: physical vessel requirements.
- `moves`: planned container moves.
- `reefer_plugs`: refrigerated container plugs active during service.
- `ops_capable`: 1 if the vessel can connect to shore power.
- `power_kw`: hoteling power demand when using shore power.
- `preferred_berth_position`: preferred berth position index.
- `priority_weight`: service priority multiplier for waiting and delay.
- `diesel_cost_per_hour`, `diesel_co2_ton_per_hour`: diesel hoteling cost
  inputs.

`data/berths.csv`

- `berth_id`: berth identifier.
- `position_index`: physical order along the quay.
- `length_limit_m`, `draft_limit_m`: physical limits.
- `yard_block`: yard block served by the berth.
- `crane_pool`: quay-crane pool for local capacity checks.

`data/handling_options.csv`

- `vessel_id`: vessel identifier.
- `crane_count`: allowed number of quay cranes.
- `duration_hours`: service duration if that crane count is selected.
- `handling_cost`: direct handling cost for that service option.

`data/ops_connectors.csv`

- `connector_id`: shore-power connector identifier.
- `covered_berths`: pipe-separated berth IDs the connector can reach.
- `max_power_kw`: connector rating.
- `outage_start_hour`, `outage_end_hour`: outage interval. Use `-1,-1` when
  there is no outage.
- `switch_buffer_hours`: time required between two successive users of the same
  connector.

`data/crane_pool_capacity.csv`

- `pool_id`: `GLOBAL` or a local crane pool.
- `hour_start`, `hour_end`: active interval for the capacity row.
- `max_cranes`: maximum active cranes in that pool during the interval.

`data/handling_stage_patterns.csv`

- `duration_hours`: service duration this profile applies to.
- `stage`: operational phase name.
- `stage_order`: phase sequence.
- `phase_hours`: number of integer service hours in the phase.
- `move_share`: share of vessel moves processed during the phase.
- `reefer_multiplier`: multiplier for reefer load during the phase.
- `crane_interference_factor`: multiplier for adjacent crane interference
  during the phase.

`data/adjacent_crane_interference.csv`

- `berth_id_a`, `berth_id_b`: adjacent berth pair.
- `max_combined_interference_units`: maximum simultaneous interference units
  across the two berths.

`data/crane_reposition_buffers.csv`

- `from_berth`, `to_berth`: ordered berth move.
- `min_crane_count`: rule applies when both consecutive services use at least
  this many quay cranes.
- `min_reposition_hours`: required gap between the first service ending and the
  next service starting.

`data/yard_block_capacity.csv`

- `yard_block`: yard block identifier.
- `hour_start`, `hour_end`: active interval for the capacity row.
- `max_reefer_plugs`: maximum simultaneous refrigerated plugs.
- `max_move_rate`: maximum average container moves per hour.

`data/tide_windows.csv`

- `vessel_id`: vessel subject to tide-window restrictions.
- `window_id`: row identifier.
- `earliest_start`, `latest_start`: inclusive start-hour window.

`data/tug_windows.csv`

- `window_id`: row identifier.
- `hour_start`, `hour_end`: half-open window.
- `max_starts`, `max_departures`: allowed movement counts.

`data/separation_rules.csv`

- `vessel_id_a`, `vessel_id_b`: vessel pair.
- `min_berth_gap`: minimum position-index difference when overlapping.

`data/service_commitments.csv`

- `service`: service identifier.
- `min_shore_power_vessels`: minimum number of calls that must use shore
  power.
- `max_total_delay_hours`: maximum total delay for the service.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the port
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the berth plan.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  validation notes.

The `solution.csv` file must have exactly these columns:

```csv
vessel_id,berth_id,start_hour,crane_count,power_mode,ops_connector
V01,B2,2,3,shore_power,OPS_A
V12,B5,24,2,diesel,
```

Use `power_mode = shore_power` when a vessel connects to a listed shore-power
connector and provide the `ops_connector`. Use `power_mode = diesel` otherwise
and leave `ops_connector` blank.

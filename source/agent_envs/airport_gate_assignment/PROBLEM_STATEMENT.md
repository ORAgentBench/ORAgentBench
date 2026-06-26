# Problem Statement

## Planning Goal

Assign every listed flight exactly once, either to a contact gate or to a remote
apron stand. The plan should be feasible for aircraft operations and acceptable
for passengers.

The airport prefers contact gates, short walking distances, terminal consistency,
and low taxi/bus effort. Remote apron stands are allowed, but they consume bus
capacity and are costly for passenger service.

You are helping the airport operations control center assign tomorrow's
turnaround flights to contact gates or remote apron stands.

This benchmark evaluates whether you can translate realistic airport planning
notes into an optimization model. The public data is intentionally presented as
an operations packet rather than as a solver recipe. Read the problem statement
and CSV files carefully before deciding what needs to be modeled.

## Time and Occupancy

All times are measured in minutes after midnight. Each flight has a scheduled arrival time and a scheduled departure time.

For gate and apron conflict checking, a flight is considered to occupy its assigned resource for a robust time interval rather than only between its scheduled arrival and departure. This robust interval begins before the scheduled arrival by the required arrival buffer and ends after the scheduled departure by the required departure buffer.

Two flights may not be assigned to the same contact gate if their robust occupancy intervals overlap.

When a contact gate is reused by consecutive flights, the model must also respect any additional turnaround buffer required between those flights. These extra buffers depend on the previous flight’s traffic region, the next flight’s traffic region, and the aircraft classes involved. The required transition time must fit between the end of the previous flight’s robust occupancy interval and the start of the next flight’s robust occupancy interval.

Remote apron stands are not modeled as individually named stands. Instead, they share a common apron capacity. At any point in time, the number of flights occupying the remote apron must not exceed the remote apron position limit specified in the configuration data.

## Assignment Rules

Every flight must have one row in the submitted solution.

For contact-gate assignments:

- the selected contact gate must be one of the real gates in the planning packet;
- the gate must be large enough and operationally approved for the assigned flight;
- flights that require a contact gate may not be moved to the remote apron;
- two flights with overlapping robust occupancy intervals may not use the same gate.

Some adjacent gates share a safety envelope. The listed pairwise restrictions
apply whenever overlapping aircraft are large enough to trigger the stated
safety rule.

Some gate pairs are flexible MARS stands. A MARS pair can handle two
narrow-body aircraft on its two component gates at the same time, but a
wide-body aircraft occupies the combined envelope. If either overlapping flight
is large enough to require the combined envelope, the two component gates may
not be used simultaneously.

The operations packet identifies pairs of turnaround records that use the same
physical aircraft. When no tow is planned between the two records, both flights
must use contact gates and remain on the same gate. The scheduled time between
the first departure and the follow-on arrival must also satisfy the minimum
turn requirement for that aircraft rotation.

Some gate groups share constrained taxiway release points during departure
banks. For each such release point and bank, the number of outbound flights
assigned to the member gates must stay within the stated metering limit.

For remote-apron assignments:

- no contact gate should be named in the submitted assignment;
- the flight must be operationally eligible for remote-apron handling;
- the number of simultaneous apron flights must stay within the configured
  remote-stand capacity;
- remote passengers consume the remote-bus capacity of their processing
  terminal. In this instance, remote-bus capacity is shared across all banks.

Remote-apron flights use the remote ramp handler for their preferred terminal.
Bank-level remote dispatch limits also apply across terminals because the bus
dispatcher and curb staging lanes are shared during each departure bank.

## Ground-Handler Capacity Rules

Every contact gate is served by a ground-handler team. Every remote-apron
flight uses the remote handler associated with its preferred terminal. The
reused-gate transition rules describe when sterile-area reset, cleaning,
towing, or boarding preparation adds extra time between consecutive turns.

For each handler team and departure bank, count the assigned turnarounds handled
by that team. The total number of assigned turnarounds must stay within the
team's bank capacity, and the wide-body subset must also stay within the team's
wide-body capacity for that bank.

## Landside Capacity Rules

The selected terminal determines which landside facilities passengers use.
For contact gates, the selected terminal is the gate's terminal. For remote
apron stands, passengers are processed through the flight's preferred terminal.

For each terminal facility and applicable traffic bank, passenger demand must
stay within the declared capacity. Departing passengers consume security
capacity in their departure bank. Arriving international passengers consume
immigration capacity in their arrival bank. Remote-apron passengers consume
remote-bus capacity through their processing terminal; in this instance, that
remote-bus capacity is shared across all banks.

## Connection Rules

The planning packet describes important connecting passenger flows. For two
contact-gate flights in the same terminal, walking time is computed from the
configured same-terminal base walk plus the configured walking time per grid
unit times the distance between the two gate coordinates.

If the gates are in different terminals, add the configured inter-terminal
transfer allowance. If either flight is assigned to the apron, use the
corresponding processing terminal and add the configured remote-connection
allowance.

Critical connections must not exceed their allowed walking time. All
connections contribute to the objective through passenger-weighted walking time.

## Objective

The hidden evaluator first checks feasibility. Infeasible plans receive no
numeric score. Among feasible plans, lower score is better:

```text
score =
  gate walking cost for arriving and departing passengers
  + passenger-weighted connection walking cost
  + taxi-time cost
  + terminal mismatch penalties
  + remote apron penalties
  + soft penalty for noncritical connection walk over target
```

All weights are in `data/config.json`.

## Data Dictionary

`data/config.json`

- Time convention, walking-time formula, apron capacity, and scoring weights.

`data/flights.csv`

- `flight_id`: flight identifier.
- `arrival_minute`, `departure_minute`: scheduled gate arrival and departure.
- `buffer_before_arrival`, `buffer_after_departure`: robust occupancy buffers.
- `aircraft_class`: 1 for narrow-body, 2 for wide-body.
- `traffic_region`: domestic, schengen, or international.
- `arriving_passengers`, `departing_passengers`: passenger loads.
- `preferred_terminal`: terminal the airline prefers.
- `must_contact_gate`: 1 if remote apron assignment is not allowed.
- `priority_weight`: service priority in penalties.
- `arrival_bank`, `departure_bank`: landside capacity periods.

`data/gates.csv`

- `gate_id`, `terminal`, `concourse`: contact-gate location.
- `x_coord`: walking-distance coordinate.
- `max_aircraft_class`: largest supported aircraft class.
- `allow_domestic`, `allow_schengen`, `allow_international`: traffic support.
- `handler_id`: ground-handler team that services flights assigned to the gate.
- `walk_to_security`, `walk_to_baggage`: passenger walking minutes.
- `taxi_in_minutes`, `taxi_out_minutes`: airside taxi estimates.

`data/facility_capacity.csv`

- `facility_id`: row identifier.
- `terminal`: terminal whose passengers use the facility.
- `flow_type`: security_departure, immigration_arrival, or remote_bus.
- `bank_id`: arrival or departure bank.
- `capacity_passengers`: declared passenger capacity.

`data/adjacent_gate_conflicts.csv`

- `gate_id_a`, `gate_id_b`: gates sharing a safety envelope.
- `aircraft_class_threshold`: conflict applies when at least one overlapping
  flight has class at least this value.
- `note`: operating explanation.

`data/mars_gate_groups.csv`

- `mars_group_id`: flexible stand group identifier.
- `gate_id_a`, `gate_id_b`: the two gates in the MARS pair.
- `widebody_class_threshold`: if either overlapping aircraft reaches this
  class, the pair cannot be used simultaneously.
- `note`: operating explanation.

`data/aircraft_rotations.csv`

- `rotation_id`: rotation identifier.
- `inbound_flight_id`, `follow_on_flight_id`: the paired turnaround records.
- `same_gate_required`: 1 if no tow is planned and the same contact gate is
  required.
- `min_turn_minutes`: minimum scheduled time from inbound departure to follow-on
  arrival.
- `note`: operating explanation.

`data/remote_bank_limits.csv`

- `bank_id`: departure bank.
- `max_remote_turnarounds`: maximum remote-apron flights that can be dispatched in that bank.
- `reason`: operating explanation.

`data/gate_turnaround_buffers.csv`

- `previous_region`, `next_region`: traffic-region transition at a reused contact gate.
- `previous_aircraft_class_min`, `next_aircraft_class_min`: aircraft-class thresholds for the transition rule.
- `extra_buffer_minutes`: additional sterile-area, cleaning, towing, or boarding reset time required between the two robust occupancy intervals.
- `reason`: operating explanation.

`data/handler_capacity.csv`

- `handler_id`: ground-handler or remote ramp-handler team.
- `bank_id`: departure bank for the capacity row.
- `max_turnarounds`: maximum flights the team can handle in that bank.
- `max_widebody_turnarounds`: maximum wide-body flights the team can handle in
  that bank.
- `note`: operating explanation.

`data/taxiway_metering.csv`

- `meter_id`: taxiway metering group.
- `bank_id`: departure bank where the restriction applies.
- `gate_id`: contact gate included in that metering group.
- `max_departures`: maximum flights assigned to listed gates in that bank.
- `reason`: operating explanation.

`data/connections.csv`

- `inbound_flight_id`, `outbound_flight_id`: connecting itinerary.
- `passenger_count`: number of connecting passengers.
- `max_walk_minutes`: acceptable walking time.
- `critical_connection`: 1 if exceeding the limit is infeasible.


## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the airport
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the assignment.
- `solution.csv`: the submitted gate plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

Submit one row per flight:

```csv
flight_id,assignment_type,gate_id
F001,gate,G_A3
F012,apron,
```

Use `assignment_type = gate` when a flight is assigned to a contact gate and
provide the `gate_id`. Use `assignment_type = apron` when a flight is assigned
to a remote apron stand and leave `gate_id` blank.




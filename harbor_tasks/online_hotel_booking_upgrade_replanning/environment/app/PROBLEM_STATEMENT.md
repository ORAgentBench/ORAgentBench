# Online Hotel Booking Upgrade Replanning

A hotel is selling rooms for a seven-night high-demand period. Booking requests arrive in online waves. For each currently visible request, the hotel must decide whether to accept the booking and, if accepted, choose a room type to hold for every night of the stay.

Accepted requests earn booking revenue but consume room inventory on each stay night. Higher room types may be used as upgrades when allowed, but upgrades carry service-recovery cost. Rejected bookings create lost-goodwill penalties. The hotel also has nightly breakfast capacity and departure-day housekeeping capacity.

You are the revenue manager for a city hotel. Booking requests arrive online before a seven-night high-demand period. In each wave, you must decide which visible requests to accept and which room type each accepted request will occupy for its whole stay.

This is a rolling online task. At the first step only the first wave of booking requests is visible. Later instructions may reveal additional requests and updated hotel capacity information. Previously communicated booking decisions must remain consistent with the rules in the problem statement.

## Data

Read every file under `/app/data`.

- `booking_requests.csv`: currently visible requests, including reveal wave, arrival and departure nights, requested and maximum upgrade room type, channel, loyalty tier, guest count, breakfast demand, accessibility requirement, revenue, rejection penalty, housekeeping load, and whether a prior accepted booking may be reassigned.
- `room_types.csv`: room type order, room-night operating cost, and upgrade compensation cost.
- `nights.csv`: the seven planning nights.
- `room_capacity_by_wave.csv`: currently available room inventory by night and room type, including accessible-room inventory.
- `operations_capacity_by_wave.csv`: nightly breakfast and housekeeping capacity for the current wave's planning packet.
- `room_type_operations.csv`: arrival setup, departure inspection, accessibility setup, upgrade-touch workload, and housekeeping team for each room type.
- `housekeeping_team_capacity.csv`: wave, night, and team-specific operating minutes for room-turn and guest-arrival work.
- `channel_policies.csv`: minimum acceptance rates by channel and the final-wave OTA share limit.
- `current_wave.json`: the current online decision wave.

## Rules

Submit one row for every request currently visible in `booking_requests.csv` and no rows for future hidden requests.

An accepted request must be assigned to a room type whose rank is at least the requested room type and at most the maximum upgrade room type. The assigned room type is held for every night from arrival through the night before departure.

Room capacity cannot be exceeded for any night and room type. Requests requiring accessible rooms also consume accessible-room inventory in their assigned room type on every stay night. Breakfast capacity is consumed on each stay night by bookings with breakfast guests. Housekeeping capacity is consumed on the departure night when that departure is inside the planning horizon. In addition, each accepted booking consumes room-type-specific operating work on arrival and departure nights. Accessibility setup and upgrade-touch work use the assigned room type's housekeeping team, so feasible plans must respect both the aggregate housekeeping pool and the nightly team-minute limits.

Platinum loyalty requests visible in the current data must be accepted. Each booking channel has a minimum acceptance rate for the current wave. In the final wave, OTA bookings may not dominate the accepted book: the accepted OTA share must stay within the public policy limit.

Online commitments matter. A request rejected in an earlier submitted plan cannot be accepted later. A request accepted earlier must remain accepted. Its assigned room type may remain unchanged. It may be moved only to a higher room type if its request row allows reassignment; downgrades are not allowed. Allowed moves incur the request's reassignment penalty.

## Objective

Maximize net booking contribution: accepted booking revenue minus room-night operating cost, upgrade compensation, breakfast service cost, housekeeping labor cost, room-type operating work, rejection penalties, and allowed reassignment penalties.

## Submission Schema

## Current required artifacts

For the current wave 1 planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
request_id,decision,assigned_room_type
```

Use `accept` or `reject` in the `decision` column. For rejected requests, leave `assigned_room_type` blank. For accepted requests, assign one valid room type from the public data.

Rejected rows should leave `assigned_room_type` blank. Accepted rows must name a valid room type.

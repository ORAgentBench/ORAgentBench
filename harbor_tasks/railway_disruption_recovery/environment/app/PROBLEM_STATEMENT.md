# Railway Disruption Recovery

A regional railway dispatcher must recover a busy bidirectional corridor after a track incident. Trains already have a published timetable and rolling-stock circulation, but the disruption blocks one critical segment for part of the planning horizon. The dispatcher may delay trains, short-turn trains at turnback-capable stations, or cancel trains, while trying to preserve passenger connections and keep rolling stock in a physically possible sequence.

You are supporting a railway control center during a corridor disruption. The goal is to produce a feasible recovery timetable with low operating delay, low cancellation impact, and low missed-connection impact.

Hard operational rules:

- Each train must be marked as `run`, `short_turn`, or `cancel`.
- A running train must visit the stations along its corridor direction in order.
- A short-turned train must stop at a turnback-capable station before reaching
  its original destination.
- A cancelled train must not include station events.
- Station event times must be nondecreasing and must respect the minimum dwell
  time at scheduled stops.
- Segment travel between adjacent stations must respect the public running time
  and any disruption window on that segment.
- Trains using the same constrained segment must be separated by the required
  headway.
- Platform numbers must exist at the station, and two trains cannot occupy the
  same platform too close together.
- Station throat routes are limited resources; arrivals and departures through
  the same station side must respect the listed route separation.
- Rolling-stock units can only operate a sequence of trains that is physically
  chainable with the unit's initial location and turn-time requirements.
- Crew assignments must also be physically chainable. A crew can only take a
  train from its current station after its ready/rest time, must be qualified
  for the train direction, and cannot exceed its single-train duty limit.
- Protected passenger connections are desirable: if both trains run through the
  transfer station, the receiving train should depart after the required
  transfer time.

Data dictionary:

- `stations.csv`: corridor order, turnback status, platform counts, and minimum
  station gap.
- `segments.csv`: adjacent station links, running times, headway rules, and
  single-track conflict groups.
- `disruption_windows.csv`: infrastructure blockage windows.
- `trains.csv`: original train plan, direction, demand, priority, rolling-stock
  preference, and allowed recovery actions.
- `rolling_stock.csv`: unit initial locations, ready times, capacities, and
  turn-time requirements.
- `crews.csv`: crew initial positions, rest requirements, qualifications, and
  duty limits.
- `station_throats.csv`: station-side interlocking route separation rules.
- `passenger_connections.csv`: important transfer flows to protect.
- `control_notes.csv`: dispatch notes that may be helpful but are not a
  replacement for the structured tables.

Submission schema:

Write `submissions/solution.json`:

```json
{
  "trains": [
    {
      "train_id": "T01",
      "status": "run",
      "rolling_stock_id": "RS1",
      "crew_id": "CR1",
      "events": [
        {"station_id": "W0", "arrival": 20.0, "departure": 22.0, "platform": 1}
      ]
    }
  ]
}
```

Use minutes from the start of the recovery horizon. For a cancelled train,
provide an empty `events` list. For a short-turned train, the final event is the
turnback station.

# Reference Model

The reference oracle uses a time-indexed mixed-integer model.

Primary decisions:

- binary block-to-bus assignment indicators for eligible route groups;
- binary charger-use indicators for feasible bus, charger, and hour tuples;
- continuous charging power for each active tuple;
- bus energy state at the start of every hour;
- binary state-of-charge band indicators for every bus-hour;
- binary session-start indicators;
- binary session-end indicators for crew unplug capacity;
- a continuous site peak-import variable.

The candidate charging tuple set removes charger plug incompatibilities and
charger outage hours. Bus unavailability is then enforced through the selected
service-block assignments, including pre-trip inspection buffers.

Constraints enforce one bus per service block, no overlapping assigned bus duty
windows, one charger per bus-hour, one bus per charger-hour, charger
stable-power ranges, state-of-charge tapering, feeder limits, site import
limits, aisle occupancy, hourly bus energy balance, departure reserve
requirements, end-of-horizon targets, minimum session length, per-bus session
limits, and hourly plug/unplug crew capacities.

The objective minimizes electricity cost, bus-specific battery-wear cost,
fixed session-start cost, and the site demand charge.

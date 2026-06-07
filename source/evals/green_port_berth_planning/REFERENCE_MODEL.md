# Reference Model

The reference solver uses a time-indexed mixed-integer model.

For each vessel it enumerates feasible candidate service patterns consisting of
a berth, start hour, listed crane-count option, and diesel or feasible
shore-power connector choice. Candidate feasibility filters include vessel
arrival, planning horizon, berth length and draft, tide windows, connector
reach, connector rating, connector outage windows, and vessel shore-power
capability.

The model selects exactly one candidate per vessel. It enforces hourly berth
capacity, global and local crane-pool capacity, shore-power connector capacity
with switch buffers, phased yard-block reefer and move-rate capacity, adjacent
crane-interference limits, high-crane repositioning buffers, tug/channel start
and departure windows, pairwise hazardous separation, and service shore-power
and delay commitments. The objective is the sum of waiting, tardiness,
handling, crane-energy, berth-deviation, diesel energy/carbon, and shore-power
costs recomputed by the evaluator.

# Reference Model

The reference solution uses a constructive matheuristic-style decomposition:

1. Sort orders by due slot and priority.
2. Assign each order to an eligible station while balancing projected station
   work.
3. Select a small set of feasible pods that covers the order lines without
   violating SKU handling restrictions or the order split limit.
4. Insert pod visits into a discrete-time resource schedule, checking station
   visit capacity, pod return buffers, aisle traffic, robot availability,
   maintenance windows, battery reserve, charging capacity, and hazmat cleaning
   gaps.
5. Add charging sessions when the selected robot cannot complete a trip while
   staying above reserve.

This is not intended to prove optimality. It is a benchmark oracle that derives
a feasible, good-quality incumbent from public data and exercises the same
submission schema that agents must produce. A stronger solver could combine
this incumbent with station-level MIPs, local search over pod choices, robot
route repair, or rolling-horizon rescheduling.

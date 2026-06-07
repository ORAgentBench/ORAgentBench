# Reference Model

This benchmark is calibrated as a Hard/L5 railway recovery task. It combines
network timetable repair, platform assignment, infrastructure headway
constraints, rolling-stock circulation, and passenger-connection preservation.

The reference solver uses a deterministic multi-start dispatch-repair
heuristic:

1. Try several dispatch orders: planned order, priority order,
   connection-protection order, and a bridge-bottleneck directional order.
2. For each dispatch order, select physically available rolling-stock and crew
   resources, preferring originals but allowing swaps when they prevent
   infeasibility.
3. Build each train's station event sequence along the corridor.
4. Delay departures to avoid disruption windows, constrained-segment headways,
   and station-throat/interlocking conflicts.
5. Assign platforms greedily while extending dwell when a train must wait.
6. Score every repaired timetable with the hidden checker and keep the best
   feasible complete plan.

This is intentionally not a proof of optimality. Strong agents should improve
the plan with rolling horizon, decomposition, local repair, swap search,
short-turn/cancellation tradeoffs, or hybrid MIP/heuristic methods.

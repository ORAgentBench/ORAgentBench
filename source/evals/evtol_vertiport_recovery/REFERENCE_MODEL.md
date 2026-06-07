# Reference Model Notes

The hidden reference solver uses a robust schedule-construction heuristic rather
than a monolithic deterministic-equivalent MIP. For each passenger request, it
tries to insert the request into all scenarios using scenario rollback. A
candidate is accepted only if every scenario can serve it with an aircraft
sequence that preserves location, battery reserve, route availability,
turnaround, pad, charger, grid, corridor, and noise limits. The evaluator then
adds policy checks for coordinated request groups, mandatory aircraft standby
windows, emergency reserve checkpoints, and scenario-specific corridor metering.

The heuristic prioritizes medical and airport requests, then narrower time
windows and higher revenue. For each scenario, it chooses an aircraft by current
location, readiness, and battery state, inserts repositioning flights when
needed, and schedules charging sessions before flights when the battery reserve
would otherwise be violated. The output is then checked by the same evaluator
used for submissions.

This oracle is intentionally a strong feasible policy, not a proof of
optimality. The benchmark rewards agents that improve on it through better
candidate generation, decomposition, MIP polishing, local search, or another
fast matheuristic under the five-minute solve budget. The new rule layers make
repair quality more important because a locally attractive flight insertion can
break a later reserve, standby, or grouped-request commitment.

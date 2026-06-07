# Instructor Notes

The task is inspired by recent passenger-oriented railway disruption
rescheduling work, especially network-level large disruption recovery with
heuristic decomposition or ADMM-style coordination. The public instance is
synthetic and small enough to run locally, but it preserves the difficult
operational structure: infrastructure blockages, single-track headway
conflicts, station platform capacity, station throat/interlocking separation,
rolling-stock feasibility, crew chainability, and passenger connections.

A plain exact model can become awkward because timetable, platform, throat,
crew, rolling-stock, and connection decisions interact through time. The
benchmark should reward agents that build feasible dispatch logic and then
improve it with solver-aware tactics.

Public docs avoid algebraic formulations, reference objective values, hidden
scoring constants beyond business-facing weights, and evaluator implementation
details.

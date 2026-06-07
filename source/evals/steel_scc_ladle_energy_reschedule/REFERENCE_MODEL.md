# Reference Model Notes

This task is a scenario-indexed SCC scheduling problem. Each heat follows its
route through BOF, optional CAS/RH, LF, and CC. The public assignment must stay
consistent across scenarios while scenario start times recover from delays and
oxygen stress.

The hidden checker treats a submitted row as an operation with a derived
duration, oxygen rate, and energy load. It enforces route order, transfer
buffers, final-refining-to-casting thermal windows, machine eligibility,
sequence-dependent setup, cast-string continuity, consistent cross-scenario
assignments, ladle compatibility and service-window disjointness, crane bucket
capacity, secondary support bucket capacity, and ladle preheat bucket capacity.

The objective is a risk-weighted operating score over scenarios. It combines
priority-weighted tardiness, temperature-loss waiting, oxygen shortage and
venting, electricity cost, caster gap deviation, oxygen cutback penalties, and
ladle preheat cost. The reference solver intentionally uses a dispatch-repair
heuristic rather than a full deterministic-equivalent MIP because the benchmark
is meant to reward feasible-first scheduling tactics under a short wall-clock
budget.

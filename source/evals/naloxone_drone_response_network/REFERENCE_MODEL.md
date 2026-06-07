# Reference Model Notes

The reference solver is a deterministic matheuristic-style construction rather
than a monolithic exact solve. It enumerates feasible launch-base subsets,
assigns each scenario-zone pair to the nearest eligible open base or to ground
fallback when flight is impossible, provisions drones and kits from the induced
scenario load, and applies a small local reassignment repair over high-risk
zones. The hidden evaluator is the authoritative oracle.

The retained mathematical structure is a stochastic emergency network design
with decision-dependent M/G/K-style queueing response times. A full exact model
would need base-open binaries, integer drone and inventory staging, scenario
dispatch decisions, backup-assignment logic, corridor-capacity coupling,
congestion constraints, equity shares, and piecewise/nonlinear queueing
approximations or reformulations.

The benchmark accepts any feasible policy and scores quality against the
generated reference metrics. The reference implementation does not expose a
valid dual bound because the heuristic is not an exact branch-and-bound solve.

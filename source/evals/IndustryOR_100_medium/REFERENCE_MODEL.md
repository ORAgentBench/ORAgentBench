# Reference Model

The reference model uses binary directed-link selection variables for the
primary path and backup path. It maximizes the primary path bottleneck
bandwidth with a small latency tie-breaker.

Main constraints:

- directed path-flow conservation from `A` to `E`,
- required service-node passage through `C`,
- simple-path in/out degree limits,
- primary and backup link eligibility,
- primary and backup latency ceilings,
- backup bottleneck bandwidth floor,
- primary bottleneck linearization,
- link disjointness,
- shared-risk group disjointness.

The model preserves the seed's max-min bandwidth path core while adding
realistic protected-service routing rules.

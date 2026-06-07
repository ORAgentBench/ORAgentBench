# Reference Model

The reference model uses binary directed-link selection variables for the
primary path and backup path of every service. It maximizes the weighted
primary-path bottleneck score with a small latency tie-breaker.

Main constraints:

- directed path-flow conservation for every service/path pair,
- required service-node passage for every service/path pair,
- simple-path in/out degree limits,
- primary and backup link eligibility,
- service-specific primary and backup latency ceilings,
- service-specific primary and backup bottleneck floors,
- primary and backup bottleneck linearization,
- same-service link disjointness,
- same-service shared-risk group disjointness,
- service-specific primary provider exclusion,
- shared link-capacity reservation across primary and backup paths of all
  services,
- single shared-risk-group outage capacity constraints with binary active-link
  state for each service, risk scenario, and link.

The model preserves the seed's max-min bandwidth path core while adding
realistic protected multi-service routing and reservation rules.

# Reference Model

The reference model is a two-stage mixed-integer distributionally robust
inventory-transportation model. First-stage variables choose regular inbound
terminal-to-depot replenishment. Second-stage variables choose scenario-specific
depot-to-station deliveries, emergency spot-market deliveries, station
shortage, and inventory trajectories.

The objective minimizes regular inbound cost plus an epsilon-contamination
distributionally robust scenario cost:

`regular_cost + (1 - epsilon) * empirical_expected_scenario_cost + epsilon * worst_observed_scenario_cost`.

The model enforces robust terminal loadability, depot inventory recursion,
station inventory recursion, depot and station tank capacity, depot reserve
levels, daily service floors, route capacity after disruption multipliers,
depot outbound capacity, product-specific depot loading-shift capacity,
take-or-pay inbound commitments, active stop limits, and emergency procurement
caps.

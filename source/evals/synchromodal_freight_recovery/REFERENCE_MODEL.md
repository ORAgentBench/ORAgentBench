# Reference Model

The reference solver builds a path-based two-stage stochastic mixed-integer
model. It first enumerates feasible nominal reservation paths and
scenario-specific recourse paths for each order, respecting release times,
lane sequencing, terminal transfer times, commodity compatibility, maximum
transfers, cancellation status, and lateness tolerance.

First-stage binary decisions reject an order or choose one reserved path.
Scenario recourse binaries choose one executable path for every accepted order
in every scenario. The model enforces lane booking capacities, disrupted
physical service capacities, scenario terminal throughput limits, and modal
share commitments for both the base plan and each scenario plan. It also
enforces accepted-TEU service floors by priority class and operator-day
reservation contract caps. Operator contract activation and under-use charges
are modeled with binary activation and continuous shortfall variables.
Additional linking variables charge spot-market penalties when a scenario path
uses lanes outside the order's reserved path.

The objective minimizes rejection and reservation cost plus expected scenario
operating cost and a CVaR-style tail-risk term. Scenario costs include scheduled
movement costs, transfer handling costs, lateness penalties, unreserved-lane
spot costs, specialty-resource overflow penalties, and emissions penalties above
the scenario cap.

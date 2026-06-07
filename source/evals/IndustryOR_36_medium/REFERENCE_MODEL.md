# Reference Model

The reference model is a mixed-integer vehicle-routing model over customer
nodes and the five available vehicles. It minimizes total Euclidean travel
distance.

Main components:

- binary arc decisions for each ordered pair of nodes and vehicle,
- binary customer-vehicle visit decisions,
- binary customer-vehicle-appointment choices,
- continuous service-start times,
- vehicle-use indicators,
- one-visit customer coverage,
- depot departure/return and route-flow continuity,
- capacity, shift, and return-time controls,
- appointment-window timing,
- dock capacity limits by dock and appointment group,
- vehicle zone eligibility,
- same-vehicle escort assignment, ordering, and start-gap rules,
- route pair conflicts.

The model keeps the seed's VRPHTW core while adding a small set of operational
rules that require coupled routing, assignment, and timing decisions.

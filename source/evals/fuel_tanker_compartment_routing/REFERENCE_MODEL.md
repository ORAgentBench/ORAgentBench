# Reference Model Notes

This task is intentionally structured as a rich industrial CVRP rather than a compact exact model. A direct arc-flow formulation would need vehicle-trip activation, route order, time propagation, terminal loading slot and bay assignment, hose-family cleanout sequencing, station access, order-to-trip assignment, order-to-compartment assignment, volume/weight limits, and middle-rear-front unloading precedence.

The bundled oracle uses a deterministic matheuristic-style construction:

1. Form district and deadline aware seed trips over stations.
2. Enumerate the legal within-trip station orders implied by the compartment group plan and keep the shorter candidate.
3. Search vehicle-swap neighborhoods for high-capacity trips that can avoid short-fill penalties.
4. Search a route-consolidation neighborhood that tries to merge compatible regional replenishment trips when the compartment precedence, vehicle access, capacity, and terminal loading rules still validate.
5. Solve each trip's compartment assignment by exhaustive search over compatible physical compartments, minimizing short-fill penalty before slack.
6. Assign each seed trip to a compatible tanker, terminal loading slot, and loading bay while respecting hose-family cleanout buffers.
7. Schedule station arrivals with waiting against hard time windows.
8. Compare several deterministic blueprint orderings and validate the best incumbent with the same evaluator used by Harbor.

The saved reference metrics use the feasible incumbent objective. No valid global bound is claimed.

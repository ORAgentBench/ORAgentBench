# Instructor Notes

This task is adapted from real fuel-distribution literature on multi-compartment tanker routing with unloading precedence and terminal loading-sequence constraints. The public data are synthetic, fixed, and intentionally non-round.

Benchmark intent:

- Test whether an agent recognizes that this is not just a vanilla CVRPTW.
- Force a coupling between routing order and physical compartment groups.
- Make the loading-rack and bay schedule affect feasible departure times, hose-family cleanout feasibility, and vehicle reuse.
- Encourage feasible-first heuristics, route loading subproblems, repair, and warm starts under a 5-minute budget.

Important review points:

- The public docs disclose every enforced rule.
- `data/source/provenance.json` must remain source-only and must not be copied into Harbor `environment/app`.
- The reference solver derives a solution from public data and evaluator logic; it does not copy a stored incumbent. It tries multiple deterministic blueprint orderings, vehicle-swap neighborhoods, and a small regional route-consolidation neighborhood, optimizes each trip's compartment assignment, and evaluates the best feasible incumbent.
- `reference_metrics.json` should keep `best_bound: null` because the oracle is heuristic.

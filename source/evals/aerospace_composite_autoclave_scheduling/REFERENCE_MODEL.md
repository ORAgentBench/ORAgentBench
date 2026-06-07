# Reference Oracle

The reference oracle is a deterministic matheuristic rather than a monolithic exact model. It creates same-recipe batch candidates using several due-date, out-time, and area-ordering strategies; packs each candidate with shelf-style two-dimensional placement checks that also balance left/right vacuum manifolds; schedules batches on eligible autoclaves with setup, maintenance, operator, fixture, cooling-lane, NDT-inspection, and peak-power feasibility checks; then keeps the best evaluator-feasible incumbent.

This mirrors the intended L5 pressure: the task is fully specified as a deterministic optimization problem, but the blend of batching, spatial placement, sequence-dependent resin cleanup, side-specific chamber resources, shared fixtures, out-time clocks, downstream inspection/cooling capacity, and energy windows makes a fast feasible-first or hybrid strategy more realistic than relying only on a large direct MIP within five minutes.

# Reference Model Notes

The reference solution is a deterministic matheuristic rather than a monolithic
exact solve. It enumerates treatment-facility subsets, assigns clinics to
compatible nearby facilities, builds capacity-, dwell-, permit-, and
co-loading-aware clinic batches, assigns batches to qualified EVs, inserts
charging events, and evaluates each candidate with the hidden evaluator. It
keeps the best feasible incumbent across several chunking and subset strategies.

The retained problem is an electric medical-waste location-routing problem with
facility opening, multi-compartment collection, time windows, load-dependent
energy, partial charging, loaded-link curfew waiting, vehicle waste-handling
permits, receiving dock windows, incompatible co-loading pairs, and
infection-risk exposure. A full exact model would require vehicle-route
sequencing, battery and load state recursion, facility activation,
compatibility, treatment capacity, charging-resource coupling, dock-window
capacity, and dwell-time constraints.

The reference oracle reports no valid dual bound because the implemented method
is heuristic. Reward quality should therefore use the fallback formula anchored
by the reference objective.

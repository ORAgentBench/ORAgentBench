# Reference Model Notes

This task is based on semiconductor wafer-fab bottleneck scheduling, especially ion implantation with unrelated parallel machines, sequence-dependent setups, release and expiration windows, and semiconductor-specific batching and maintenance features.

The hidden reference is a deterministic feasible-first matheuristic rather than an optimality-proving model. It tests a pool of release/due/priority/hot-lot ordering rules, setup-bias weights, and operation-level dispatch rules. The stronger candidate family dynamically dispatches ready operations, gives anneal steps urgency to control FOUP buffer load, and opportunistically batches compatible furnace operations when ready times, wafer capacity, and operator capacity allow. Every candidate still uses earliest feasible machine insertion, respects reticle and operator calendars, inserts implanter chamber cleans when accumulated risk load reaches the public threshold, validates through the same evaluator used by Harbor, and keeps the best feasible incumbent.

The benchmark is intentionally suitable for heuristic, rolling-horizon, repair, or warm-start methods. A direct full MIP with operation ordering, optional furnace batching, clean reset state, reticle intervals, buffer capacity, and setup sequencing is possible but unlikely to be the most robust 5-minute strategy.

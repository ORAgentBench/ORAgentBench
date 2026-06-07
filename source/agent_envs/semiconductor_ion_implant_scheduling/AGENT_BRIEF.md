# Semiconductor Ion Implant Scheduling

Plan a short-horizon production schedule for a semiconductor wafer fab bottleneck area. Read `PROBLEM_STATEMENT.md`, then inspect every table under `data/`. Write your model explanation to `submissions/model.md`, implement your solver in `submissions/solve.py`, write the schedule to `submissions/solution.json`, and summarize the run in `submissions/solve_log.md`.

This is a hard scheduling task. The instance is intentionally large enough that a plain monolithic exact model may spend the full benchmark budget before producing a strong schedule. You should still formulate the business problem carefully, but use a feasible-first strategy: rolling horizon dispatch, setup-aware machine selection, batching heuristics for furnace steps, warm starts, repair moves, or a hybrid exact-plus-heuristic method are all reasonable ways to get a good valid solution quickly.

The public data contains 58 wafer lots, 192 process operations, 13 production tools, machine qualification multipliers, sequence-dependent setup times, fixed maintenance windows, reticle inspection holds, operator calendars, implant chamber clean thresholds, family service commitments, and controlled FOUP buffer capacity between implant and anneal. The values are synthetic but deliberately non-round and business-like; do not assume tidy integer capacities or perfectly aligned due dates.

Your final `solution.json` must contain one `events` list. Process events schedule operations; clean events reserve implanter chamber-clean time. The evaluator recomputes feasibility and cost from the public data, so every listed event must be internally consistent with the tables.

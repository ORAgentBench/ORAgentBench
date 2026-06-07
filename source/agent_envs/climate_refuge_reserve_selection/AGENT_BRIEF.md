# Climate Refuge Reserve Selection

You are helping a coastal conservation agency choose a one-year portfolio of wetland and upland-migration parcels. The agency can protect, restore, or secure migration easements on selected parcels before knowing which sea-level, salinity, restoration-success, and development-pressure scenario will occur.

Read `PROBLEM_STATEMENT.md` and every file under `data/`. Create:

- `submissions/model.md`: a complete mathematical model in your own words.
- `submissions/solve.py`: a solver that builds a plan from the public data.
- `submissions/solution.csv`: the selected parcel-action portfolio.
- `submissions/solve_log.md`: command log, solver status, objective estimate, and validation notes.

This is a knapsack / selection / covering task. The data are intentionally too large for hand reasoning: 260 parcels, 100 conservation features, 24 scenarios, and sparse parcel-feature habitat links. A direct MIP should be viable, but the action choice, feature coverage, regional implementation rules, conflict pairs, and robust scenario floor create real branch-and-bound pressure. If a full solve is slow, first build a feasible portfolio using greedy coverage or regional quotas, then let SCIP improve or polish the selected candidate set.

Use only the public files in `/app/data`. Do not use the internet or hidden evaluator files.

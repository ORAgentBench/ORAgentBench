# Railway Disruption Recovery

You are supporting a railway control center during a corridor disruption. Read
`PROBLEM_STATEMENT.md` and every file under `data/`, then create:

- `submissions/model.md`
- `submissions/solve.py`
- `submissions/solve_log.md`
- `submissions/solution.json`

The recovery plan must decide which trains run, when they visit each station,
which platform they use, which rolling-stock unit operates them, and which crew
works each train. The
solution must respect blocked infrastructure, station platform capacity,
minimum running/dwell times, headway separation on constrained track sections,
station throat separation, rolling-stock turn times, crew chainability, and
protected passenger connections.

This is a hard recovery problem. A monolithic exact formulation can be useful
for pieces of the problem, but a practical solution should probably use a
dispatching heuristic, rolling horizon, repair search, warm starts, or another
hybrid strategy to get a feasible high-quality plan quickly.

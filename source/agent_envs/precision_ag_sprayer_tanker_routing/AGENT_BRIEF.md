# Precision Agriculture Sprayer-Tanker Routing

You are planning a one-day precision spraying operation. Read `PROBLEM_STATEMENT.md` and every file under `data/`, then create:

- `submissions/model.md`: your mathematical model and solution strategy.
- `submissions/solve.py`: runnable code that builds a plan from the public data.
- `submissions/solution.json`: the route and synchronized service plan.
- `submissions/solve_log.md`: commands run, solver status, feasibility checks, and objective value if available.

This is a rich routing problem with synchronized field refills, weather-window feasibility, and pad congestion. A plain monolithic routing model can spend the full solve limit without finding a good incumbent, especially if it treats every possible sequence and every meeting time naively. Before coding, decide whether you need a faster strategy such as clustering, route construction, synchronized insertion, local search, repair, restricted MIP subproblems, or a hybrid exact-plus-heuristic approach. First obtain a feasible auditable plan, then improve travel, waiting, lateness, and application-quality penalties within the available time.

The final solution must be produced from scratch from the public data. Do not use hidden evaluator files or external data.

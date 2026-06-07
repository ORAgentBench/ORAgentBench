# Agent Brief: Fuel Tanker Compartment Routing

You are planning one day of liquid-fuel replenishment for a regional terminal. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build a model or a strong hybrid method, and submit all required files under `/app/submissions`.

Required files:
- `/app/submissions/model.md`
- `/app/submissions/solve.py`
- `/app/submissions/solve_log.md`
- `/app/submissions/solution.json`

This is a hard routing-and-loading task. A single monolithic vehicle-routing MIP may struggle inside the benchmark time limit because the route sequence, loading-slot and bay schedule, hose-family cleanout buffers, vehicle choice, tank-compartment assignment, and unloading-precedence rules interact tightly. It is acceptable, and likely useful, to use a feasible-first strategy: cluster or sweep stations into candidate trips, repair infeasible loading plans, warm-start a MIP, solve route-loading subproblems, schedule bay cleanouts greedily, or run local-search / large-neighborhood improvements around a valid incumbent.

Your final solution must be derived from the public data. Use PySCIPOpt for any exact optimization components you build, and keep the total solve effort within `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` if that environment variable is set.

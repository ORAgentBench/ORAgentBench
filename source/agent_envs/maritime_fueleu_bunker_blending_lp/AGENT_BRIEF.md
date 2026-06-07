# Agent Brief

Plan a 2026 marine-fuel procurement and voyage fuel-allocation program for a liner carrier subject to FuelEU-style carbon-intensity pressure, EU ETS exposure, uncertain fuel prices, and port-level supply limits.

Read `/app/PROBLEM_STATEMENT.md` and every table in `/app/data`. Create `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

This is intended to be a continuous linear-programming task. Do not introduce binary variables unless you have a very specific reason; they will make the instance unnecessarily hard. The full scenario expansion is still fairly large, so build sparse variables only for eligible vessel-fuel combinations, avoid dense zero rows in the output, and prioritize a feasible LP solution before spending time on refinements. A direct PySCIPOpt LP solve should be viable if the model is represented cleanly, but a bloated formulation may waste the 5-minute solve budget.

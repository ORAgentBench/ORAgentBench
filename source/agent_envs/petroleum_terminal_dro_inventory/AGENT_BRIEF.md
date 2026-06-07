# Petroleum Terminal DRO Inventory

You are planning a six-day regional fuel replenishment and response policy for
a downstream petroleum distributor. Work only with the files in `/app/data` and
submit artifacts under `/app/submissions`.

Read `PROBLEM_STATEMENT.md` carefully before coding. This is a hard
distributionally robust inventory-transportation task. A plain monolithic model
with every inactive lane and scenario variable may struggle under the benchmark
budget. You should first secure a feasible policy and then improve it. Useful
approaches may include lane filtering, inventory-first construction, scenario
repair, decomposition by first-stage inbound plan and second-stage dispatch,
warm starts, local search over depot buffers, or a hybrid heuristic-plus-exact
refinement. Pay particular attention to take-or-pay inbound commitments and
depot/product loading-shift limits; they can make a policy infeasible even when
aggregate inventory and fleet capacity look adequate.

Required outputs:

- `/app/submissions/model.md`: your mathematical modeling notes and main
  assumptions.
- `/app/submissions/solve.py`: a script that builds the solution from the
  public data.
- `/app/submissions/solution.csv`: the replenishment and scenario-response
  policy in the required schema.
- `/app/submissions/solve_log.md`: commands run, solver or heuristic status,
  objective if available, and validation checks.

The score rewards feasible policies with low regular terminal-to-depot
replenishment cost and low distributionally robust scenario cost. Lower
objective is better.

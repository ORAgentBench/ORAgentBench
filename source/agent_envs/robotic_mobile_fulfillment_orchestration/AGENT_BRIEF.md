# Robotic Mobile Fulfillment Orchestration

You are planning a same-day wave in a robotic mobile fulfillment warehouse. Read
`PROBLEM_STATEMENT.md` and every file under `data/`, then create:

- `submissions/model.md`
- `submissions/solve.py`
- `submissions/solve_log.md`
- `submissions/solution.csv`

The plan must decide which pods are brought to which stations, which robot
performs each pod trip, when each trip starts, which order lines are picked
during that visit, and when robots use chargers. The warehouse is small enough
to model explicitly, but the station, pod, robot, battery, aisle congestion,
cold-chain, hazmat, order split, robot maintenance, and promise-group timing
rules interact strongly.

This is an expert-level task. A full monolithic MIP may be too slow or too weak
within the benchmark solve budget. You should still write a clear mathematical
model, but a practical implementation may need a constructive heuristic, rolling
horizon, repair search, decomposition by station or pod family, warm starts, or
a hybrid exact-plus-heuristic method to produce a good feasible plan quickly.

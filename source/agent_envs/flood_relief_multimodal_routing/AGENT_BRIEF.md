# Flood Relief Multimodal Routing

You are planning last-mile relief deliveries after a flood. Read
`PROBLEM_STATEMENT.md` and every file under `data/`, then build an optimization
model and solver that produces:

- `submissions/model.md`
- `submissions/solve.py`
- `submissions/solve_log.md`
- `submissions/solution.csv`

The plan must route the relief truck from the depot through selected staging
points and back to the depot. The truck carries relief kits plus one drone and
one inflatable boat. Each shelter must be served exactly once by an allowed
mode. Use the public data to decide which staging points to visit, which
shelters to serve directly by truck, which single-stop drone sorties to fly,
and which multi-stop boat trips to run from boat-capable staging points.

The benchmark rewards feasible plans with low combined response time and delay
penalty. Larger instances of this problem are difficult to solve exactly, so a
high-quality heuristic or hybrid exact-plus-heuristic approach is appropriate.

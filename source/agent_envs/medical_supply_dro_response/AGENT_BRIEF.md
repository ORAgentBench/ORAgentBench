# Medical Supply DRO Response

You are planning a five-day emergency medical-supply response policy for a
regional health authority. Work only with the files in `/app/data` and submit
your artifacts under `/app/submissions`.

Read `PROBLEM_STATEMENT.md` carefully before coding. The instance is meant to
be solved under a short benchmark budget. A direct monolithic mixed-integer
model may be too slow if it is written with weak indexing or too many inactive
shipment variables. You may use a faster method such as a filtered-lane model,
rolling-horizon construction, warm starts, repair heuristics, or a hybrid
heuristic-plus-exact refinement, provided the final CSV follows the required
schema and passes the checker.

Required outputs:

- `/app/submissions/model.md`: your mathematical modeling notes and main
  assumptions.
- `/app/submissions/solve.py`: a solver script that builds the solution from
  the public data.
- `/app/submissions/solution.csv`: the response policy in the required schema.
- `/app/submissions/solve_log.md`: commands run, solver/heuristic status,
  objective if available, and validation checks.

The score rewards feasible policies with low activation, stock, reserved
capacity, production, transport, emergency purchase, shortage, delay, tail, and
distributional-stress cost. Lower objective is better.

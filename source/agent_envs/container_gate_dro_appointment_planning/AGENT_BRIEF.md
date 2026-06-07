# Container Gate DRO Appointment Planning

You are advising the landside planning team for a medium-size container
terminal. Build a same-day appointment plan that controls truck arrivals before
the operating scenario is known, then provide a scenario response plan that
shows how the terminal would admit and serve trucks after demand and yard
capacity conditions are revealed.

Read `PROBLEM_STATEMENT.md` and all files under `data/`. Write:

- `submissions/model.md`: your complete mathematical model and any simplifying
  assumptions.
- `submissions/solve.py`: a solver that reads the public data and writes the
  required solution file from scratch.
- `submissions/solve_log.md`: commands run, solver status, objective if known,
  and validation or sanity checks.
- `submissions/solution.csv`: the appointment, labor, admission, and yard
  service policy in the required schema.

This is a hard benchmark instance. A monolithic time-indexed model is possible,
but it can burn the 5-minute per-solve budget if written loosely. Prefer a
  feasible-first method: tighten eligibility sets, use cumulative queue-flow
  constraints, generate a good initial plan, decompose first-stage slot decisions
  from scenario service recourse when helpful, or combine a fast heuristic with
  SCIP polishing. Pay particular attention to the special rule tables for
  inspection-lane mix limits, shared swing-team pools, and scenario service
  commitments. The final answer is judged by feasibility first and then by a
  distributionally robust cost score, so a robust feasible incumbent is more
  valuable than an unfinished exact search.

You are in online decision wave 1. Build the initial same-day grocery order acceptance and slot plan for the currently visible orders.

Work only inside `/app`. Read`/app/PROBLEM_STATEMENT.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use the CSV schema described in `/app/PROBLEM_STATEMENT.md`. Future order waves are not visible yet. This step has a 20 minute agent budget; first produce a feasible plan, then improve contribution margin with a compact exact model, a repair heuristic, or a hybrid approach.

Note: Use SCIP relative gap `0.0005`. If `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` is set, use a time limit no larger than that value. Preserve solution values with precision up to `1e-8` after the decimal point.
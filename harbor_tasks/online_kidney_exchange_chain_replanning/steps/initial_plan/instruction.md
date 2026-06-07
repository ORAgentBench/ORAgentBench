You are in wave 1. Build the first visible kidney exchange clearing plan.

Work only inside `/app`. Read
`/app/PROBLEM_STATEMENT.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use the CSV schema described in `/app/PROBLEM_STATEMENT.md`. First find a
feasible exchange plan, then improve quality with enumeration,
repair, local search, a compact set-packing model, or a hybrid
method if time remains.

Note: Use SCIP relative gap `0.0005`. If `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` is set, use a time limit no larger than that value. Preserve solution values with precision up to `1e-8` after the decimal point.

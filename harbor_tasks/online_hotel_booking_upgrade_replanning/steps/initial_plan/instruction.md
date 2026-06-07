You are in online booking wave 1. Build the initial hotel booking acceptance and room-type assignment plan for the currently visible requests.

Work only inside `/app`. Read`/app/PROBLEM_STATEMENT.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use the CSV schema described in `/app/PROBLEM_STATEMENT.md`. Future booking waves are not visible yet. This step has a 20 minute agent budget; first produce a feasible plan, then improve net contribution using a compact exact model or a fast repair heuristic.

Note: Use SCIP relative gap `0.0005`. If `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` is set, use a time limit no larger than that value. Preserve solution values with precision up to `1e-8` after the decimal point.
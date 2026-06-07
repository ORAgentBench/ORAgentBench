You are in week 0. Build the initial robust production and distribution plan for weeks 1-8.

Work only inside `/app`. Read `/app/PROBLEM_STATEMENT.md` and all files under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use PySCIPOpt in your solve script. The plan must use the required long CSV schema described in `/app/PROBLEM_STATEMENT.md`.

This step has a 40 minute agent budget. First produce a correct feasible plan, then improve operating cost if time remains.

Note: Use SCIP relative gap `0.0005`. If `ORCLAW_SOLVE_TIME_LIMIT_SECONDS` is set, use a time limit no larger than that value. Preserve solution values with precision up to `1e-8` after the decimal point.

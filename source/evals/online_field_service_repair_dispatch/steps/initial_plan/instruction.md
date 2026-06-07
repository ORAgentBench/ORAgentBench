You are in field-service repair wave 1. Build the initial technician dispatch plan for currently visible tickets only.

Work only inside `/app`. Read `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/EVENT_NOTICE.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use the CSV schema described in `/app/AGENT_BRIEF.md`. Do not assume future repair waves. This step is time-limited; first produce a feasible dispatch, then improve operating cost with a route-aware heuristic, restricted exact model, repair search, or hybrid method.

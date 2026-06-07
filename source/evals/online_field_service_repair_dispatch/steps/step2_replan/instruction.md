You are now in repair wave 2. New outage tickets and updated van-stock information are visible.

Work only inside `/app`. Read `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/EVENT_NOTICE.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_step2.md`
- `/app/submissions/solve_step2.py`
- `/app/submissions/step2_replan.csv`
- `/app/submissions/solve_log_step2.md`

Use the CSV schema described in `/app/AGENT_BRIEF.md`. Do not assume future repair waves. This step is time-limited; first produce a feasible dispatch, then improve operating cost with a route-aware heuristic, restricted exact model, repair search, or hybrid method.

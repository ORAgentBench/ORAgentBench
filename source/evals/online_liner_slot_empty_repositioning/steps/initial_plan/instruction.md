You are at the initial liner-control decision point. Build the initial booking acceptance, loaded-container path, empty repositioning, and lease plan for currently visible bookings only.

Work only inside `/app`. Read `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/EVENT_NOTICE.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Use the CSV schema described in `/app/AGENT_BRIEF.md`. Do not assume future booking packets or disruptions. This step is time-limited; first produce a feasible plan, then improve profit with a compact network model, path-based heuristic, inventory repair, restricted MIP, or hybrid method.

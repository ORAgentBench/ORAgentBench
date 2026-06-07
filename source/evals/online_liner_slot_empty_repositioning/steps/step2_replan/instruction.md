You are at step 2 of the liner-control problem. A new event notice and booking packet are now visible. Replan from the approved initial plan while preserving frozen commitments.

Work only inside `/app`. Reread `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/EVENT_NOTICE.md`, and every file under `/app/data/`.

Required outputs:

- `/app/submissions/model_step2.md`
- `/app/submissions/solve_step2.py`
- `/app/submissions/step2_replan.csv`
- `/app/submissions/solve_log_step2.md`

Use the same CSV schema. The previous `/app/submissions/initial_plan.csv` remains available and frozen-window decisions must be respected. Feasibility comes first; then improve profit with repair, decomposition, restricted exact solves, or local search.

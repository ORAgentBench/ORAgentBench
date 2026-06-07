You are now in online decision wave 2. Additional customer orders have arrived.

Read `/app/EVENT_NOTICE.md`, the current files under `/app/data/`, and your earlier `/app/submissions/initial_plan.csv` before replanning.

Required outputs:

- `/app/submissions/model_step2.md`
- `/app/submissions/solve_step2.py`
- `/app/submissions/step2_replan.csv`
- `/app/submissions/solve_log_step2.md`

Your wave 2 plan must include every order currently visible in `/app/data/orders.csv`. Preserve earlier accept/reject commitments and only move previously accepted orders when the public rules allow it. This step has a 15 minute agent budget, so favor a fast feasible construction plus targeted improvement over long repeated full solves.

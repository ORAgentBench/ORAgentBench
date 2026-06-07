You are now at the start of week 2. Week 1 has already executed and cannot be changed.

Read `/app/PROBLEM_STATEMENT.md`, `/app/EVENT_NOTICE.md`, `/app/state/week2_state.json`, and all current files under `/app/data/`. The data packet has been updated for the week 2 disruption, including any frozen-commitment and pipeline-receipt files that are now present.

Required outputs:

- `/app/submissions/model_step2.md`
- `/app/submissions/solve_step2.py`
- `/app/submissions/step2_replan.csv`
- `/app/submissions/solve_log_step2.md`

Your revised plan should cover weeks 2-8 only. Start from the carried-forward state in `/app/state/week2_state.json`. Do not include week 1 rows in the revised plan.

This step has a 20 minute agent budget. Preserve feasibility first; then reduce cost, shortage, emergency purchases, unnecessary changes from the initial plan, and avoid violating near-term released commitments.

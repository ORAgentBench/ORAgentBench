You are now at week 2. The environment has been updated with an event notice, revised data, frozen commitment rules, pipeline receipts, and the state produced from the approved initial plan.

Work only inside `/app`. Read `/app/EVENT_NOTICE.md`, `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/state/week2_state.json`, and all files under `/app/data/`.

Required outputs:

- `/app/submissions/model_step2.md`
- `/app/submissions/solve_step2.py`
- `/app/submissions/step2_replan.csv`
- `/app/submissions/solve_log_step2.md`

Use PySCIPOpt. Replan weeks 2-10 only. This is a recovery plan: start from `/app/state/week2_state.json`, use `/app/submissions/initial_plan.csv` as the approved baseline, preserve frozen commitments where required, include pipeline receipts as already committed inbound orders, and account for replanning costs.

This step has a 20 minute agent budget. First produce a correct feasible replan, then improve operating cost if time remains.

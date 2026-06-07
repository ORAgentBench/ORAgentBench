You are now at week 4. The environment has been updated again with a new event notice, revised data, frozen commitment rules, pipeline receipts, and the state produced from the approved week 2 replan.

Work only inside `/app`. Read `/app/EVENT_NOTICE.md`, `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/state/week4_state.json`, and all files under `/app/data/`.

Required outputs:

- `/app/submissions/model_step3.md`
- `/app/submissions/solve_step3.py`
- `/app/submissions/step3_replan.csv`
- `/app/submissions/solve_log_step3.md`

Use PySCIPOpt. Replan weeks 4-10 only. This is a recovery plan: start from `/app/state/week4_state.json`, use `/app/submissions/step2_replan.csv` as the approved baseline, respect the freezer-capacity outage and priority demand, preserve frozen commitments, include pipeline receipts as already committed inbound orders, and account for replanning costs.

This step has a 20 minute agent budget. First produce a correct feasible replan, then improve operating cost if time remains.

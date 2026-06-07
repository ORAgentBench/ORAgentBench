You are now at week 6. A more complex outbreak-response event has changed the operating model.

Work only inside `/app`. Read `/app/EVENT_NOTICE.md`, `/app/AGENT_BRIEF.md`, `/app/PROBLEM_STATEMENT.md`, `/app/state/week6_state.json`, and all files under `/app/data/`.

Required outputs:

- `/app/submissions/model_step4.md`
- `/app/submissions/solve_step4.py`
- `/app/submissions/step4_replan.csv`
- `/app/submissions/solve_log_step4.md`

Use PySCIPOpt. Replan weeks 6-10 only. This is a recovery plan: start from `/app/state/week6_state.json`, use `/app/submissions/step3_replan.csv` as the approved baseline, preserve the frozen portion of that plan, include pipeline receipts as already committed inbound orders, and account for replanning costs.

The updated data also introduces the `validated_shipper` decision variable and the table `validated_shipper_policy.csv`. You must modify the model, not just rerun the old one: specified outbreak shipments must be covered by an integer number of qualified temperature-monitoring shipper boxes, subject to box payload limits, weekly box availability, and box costs.

This step has a 20 minute agent budget. First produce a correct feasible replan, then improve operating cost if time remains.

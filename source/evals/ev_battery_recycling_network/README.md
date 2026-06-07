# EV Battery Recycling Network Eval

Hidden evaluator for the `ev_battery_recycling_network` Harbor task.

The public task is a deterministic multi-commodity network-flow and facility
activation model for a regional EV battery reverse-logistics network. The
evaluator strictly parses the submitted long-table CSV, reconstructs all public
flow balances and policy rules, and recomputes total net cost and carbon
emissions from public data.

Expected public output:

- `submissions/model.md`
- `submissions/solve.py`
- `submissions/solve_log.md`
- `submissions/solution.csv`

Primary score: minimize `total_cost`.

# Instructor Notes

This task is intended to be an L5 hard Harbor benchmark.

The public problem is deliberately business-facing but complete: all rules
checked by the evaluator are described in `PROBLEM_STATEMENT.md`. The hidden
evaluator does not use the source provenance or a hidden data table.

Why it is hard:

- two-stage scenario policy with locked nonanticipative controls;
- multi-period storage state and overflow clipping;
- inter-basin travel delays that create lagged transfer queues;
- continuous control volumes coupled to binary activity/start logic;
- tidal outfall and treatment capacities that change by scenario and slot;
- group staffing/channel limits, start budgets, and rolling duty windows;
- tail-risk scoring, district service penalties, and first-flush penalties;
- long-table policy output across scenarios, controls, and time.

The reference solver uses a PySCIPOpt deterministic-equivalent MIP and can still
hit the time limit before proof. Agents should be encouraged to produce a
feasible strategy early, then improve by decomposition, rolling horizon, repair,
or restricted MIP search.

No extra Python libraries beyond the current Harbor base image stack are needed.
The local source validation may be run with the user's `or` conda environment
because it contains PySCIPOpt and an unrestricted Gurobi license, but the task
itself does not require Gurobi.

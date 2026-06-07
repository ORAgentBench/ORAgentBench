# Agent Brief

Plan a winter-storm deicing resource posture for a hub airport. Read `/app/data`, write a complete mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.

The instance is a scenario-based resource allocation task, not a detailed aircraft sequence. A direct MIP should be tractable if you keep the staged trucks and fluid decisions separate from the scenario service decisions. Use the scenario tables to test the plan against heavier snow, lower pad productivity, and larger aircraft mixes rather than optimizing only for the average day.

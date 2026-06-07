# Agent Brief

Plan which uncertain air-cargo booking requests to commit to passenger-belly aircraft capacity. Read `/app/data`, write a complete mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.

This task has more rows than a toy assignment problem because every accepted order must remain feasible across multiple order-arrival and payload-capacity scenarios. A direct MIP should still be practical, but use compatibility filtering and tight aircraft-capacity constraints before solving. If the full model is slow, first build a feasible assignment for the high-priority and high-margin requests, then improve it with short restricted solves around the selected aircraft-order pairs.

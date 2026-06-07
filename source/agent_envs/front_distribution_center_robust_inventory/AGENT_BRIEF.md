# Agent Brief

Plan tomorrow's opening inventory for a front distribution center that serves neighborhood grocery orders with uncertain basket demand. Read `/app/data`, write a complete mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.

This is a compact stochastic inventory task: a direct MIP should be tractable, but avoid an unnecessarily loose formulation because every scenario has basket-level recourse. If a full solve is slow, first build a feasible pack-size inventory plan, then improve it with short restricted solves or local adjustments around the stocked SKU set.

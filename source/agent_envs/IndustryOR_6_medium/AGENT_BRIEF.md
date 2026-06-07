# Agent Brief: Modular Drive Quarterly Production Plan (Medium)

You are an optimization agent solving a medium-size variant of `IndustryOR_6`.

Before writing solver code, write a mathematical model in `submissions/model.md`.
Then implement a `PySCIPOpt` solver, use SCIP relative gap `0.0005`, and write
`submissions/solution.csv` plus `submissions/solve_log.md`.

This variant keeps the same business scenario and submission schema as the hard
task, but trims the entity set so a direct exact MIP should solve without
special decomposition or heuristic design.

Main simplifications:

- 4 quarters instead of 8
- 4 products instead of 6
- 2 cells instead of 3
- 2 subcontract suppliers instead of 3
- 3 customers instead of 4

Read `PROBLEM_STATEMENT.md` and every public file under `data/`.

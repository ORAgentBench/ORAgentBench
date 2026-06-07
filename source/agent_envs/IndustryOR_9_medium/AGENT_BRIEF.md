# Agent Brief: Toy Product Launch and Production Plan (Medium)

You are an optimization agent solving a medium-size variant of `IndustryOR_9`.

Before writing solver code, write a mathematical model in `submissions/model.md`.
Then implement a `PySCIPOpt` solver, use SCIP relative gap `0.0005`, and write
`submissions/solution.csv` plus `submissions/solve_log.md`.

This variant keeps the same business scenario and submission schema as the hard
task, but trims the entity set so a direct exact MIP should solve without
special decomposition or heuristic design.

Main simplifications:

- 8 months instead of 12
- 4 SKUs instead of 8
- 2 plants instead of 3
- 2 suppliers instead of 3
- 3 channels instead of 4

Read `PROBLEM_STATEMENT.md` and every public file under `data/`.

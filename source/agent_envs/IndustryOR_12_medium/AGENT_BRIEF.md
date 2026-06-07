# Agent Brief: Red Star Container Substitution Plan (Medium)

You are an optimization agent solving a medium-size variant of `IndustryOR_12`.

Before writing solver code, write a mathematical model in `submissions/model.md`.
Then implement a `PySCIPOpt` solver, use SCIP relative gap `0.0005`, and write
`submissions/solution.csv` plus `submissions/solve_log.md`.

This variant keeps the same business scenario and submission schema as the hard
task, but trims the entity set so a direct exact MIP should solve without
special decomposition or heuristic design.

Main simplifications:

- 6 months instead of 9
- 6 products instead of 9
- 2 plants instead of 3
- 3 channels instead of 4
- only contracts fully contained in the shorter horizon

Read `PROBLEM_STATEMENT.md` and every public file under `data/`.

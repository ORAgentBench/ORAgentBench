# Agent Brief

Plan furnish blending, paper-machine loading, inventory, and service recovery for a recycled-paper mill group.

Read `/app/PROBLEM_STATEMENT.md` and all files in `/app/data`. Create `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

This task is a continuous linear program. Avoid integer setup or sequencing variables; the grade-change losses are already embedded in the public capacity table. The scenario-expanded model is moderately large, so use sparse variables only for compatible machine-grade and non-banned source-grade combinations. A direct PySCIPOpt LP solve should work if the formulation is clean; dense all-pairs variables and unnecessary zero output rows will waste the time budget.

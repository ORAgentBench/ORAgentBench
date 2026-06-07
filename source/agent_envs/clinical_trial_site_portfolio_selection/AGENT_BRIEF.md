# Clinical Trial Site Portfolio Selection

You are helping a sponsor and CRO choose a global site portfolio for an eight-month enrollment window. The same selected sites and activation tiers must perform well across uncertain recruitment scenarios with different disease prevalence, startup delay, dropout, and screening-failure conditions.

Read `PROBLEM_STATEMENT.md` and every file under `data/`. Create:

- `submissions/model.md`: a complete mathematical model in your own words.
- `submissions/solve.py`: a solver that builds a plan from the public data.
- `submissions/solution.csv`: the selected site-tier portfolio.
- `submissions/solve_log.md`: command log, solver status, objective estimate, and validation notes.

This is a knapsack / selection / covering task. The instance is intentionally too large for manual reasoning: 340 candidate sites, 4 activation tiers, 140 trial cohorts, 28 enrollment scenarios, and sparse site-cohort enrollment links. A direct MIP should be viable, but country caps, region rules, activation-tier eligibility, equity coverage, and robust scenario value create real branch-and-bound pressure. If a full solve is slow, first build a feasible site portfolio with regional quotas, then let SCIP improve the selected candidate set.

Use only the public files in `/app/data`. Do not use the internet or hidden evaluator files.

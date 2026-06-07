# Wastewater Sentinel Site Selection

You are helping a city public-health laboratory choose a weekly wastewater sentinel monitoring network. The same selected sampling sites, sampler methods, and weekly sample counts must work across several plausible outbreak scenarios with different pathogen targets, sewershed signal decay, and neighborhood risk patterns.

Read `PROBLEM_STATEMENT.md` and every file under `data/`. Create:

- `submissions/model.md`: a complete mathematical model in your own words.
- `submissions/solve.py`: a solver that builds a plan from the public data.
- `submissions/solution.csv`: the selected site plan.
- `submissions/solve_log.md`: commands, solver status, objective estimate, and validation notes.

This is a knapsack/selection/covering task. It is not intended to be hand-solved: the instance has 144 candidate sites, 68 tracts, 20 outbreak scenarios, and sparse site-to-tract coverage data. A direct MIP is a reasonable approach, but the combination of budget, sampler method choice, district crew caps, trunk conflicts, equity coverage, and robust scenario floor can create enough branch-and-bound pressure that a quick feasible-first strategy is useful. If a full model is slow, start with a greedy or restricted-site solution, then use SCIP to polish it or prove a gap.

Use only public data in `/app/data`; do not use the internet or hidden evaluator files.

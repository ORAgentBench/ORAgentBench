# Recycling MRF Stochastic Sorting Plan

You are planning one operating shift for a regional materials recovery facility (MRF). The facility receives municipal recycling batches from several collection zones. The same pre-shift staffing and line-opening plan must work across several possible realizations of inbound volume, material mix, labor drag, and buyer demand.

Read `PROBLEM_STATEMENT.md` and every file under `data/`. Create:

- `submissions/model.md`: a complete mathematical model in your own words.
- `submissions/solve.py`: a solver that builds a solution from the public data.
- `submissions/solution.csv`: the required plan.
- `submissions/solve_log.md`: command log, solver status, objective estimate, and validation notes.

The instance is intentionally larger than a hand-solvable toy: 44 inbound batches, 10 sorting lines, 5 commodity contracts, and 14 scenarios. A direct exact MIP can work, but the 0.1-ton processing granularity and scenario recourse rows may create branch-and-bound pressure. Start by producing a feasible plan, then improve it. If a full solve is slow, use faster tactics such as eligibility filtering, preassigning obvious streams, fixing weak lines, solving restricted subproblems, warm-starting with a greedy plan, or running a short exact solve after a heuristic construction.

Your solution must be reproducible from scratch with no internet access and no hidden files. Use only the public data in `/app/data`.

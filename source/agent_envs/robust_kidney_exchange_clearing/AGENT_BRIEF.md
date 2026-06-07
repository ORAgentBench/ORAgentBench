# Agent Brief: Robust Kidney Exchange Clearing

You are supporting a regional kidney exchange program preparing one quarterly
clearing run. Work inside this task directory, read the full problem statement
and every file under `data/`, then create:

- `submissions/model.md`: a clear mathematical/algorithmic model of your
  decisions, objective, risk handling, and feasibility checks.
- `submissions/solve.py`: a runnable solver that builds a clearing plan from
  the public data.
- `submissions/solution.json`: the selected exchange cycles and altruistic
  chains in the required schema.
- `submissions/solve_log.md`: commands run, solve status, objective/score if
  available, and validation checks.

This is an expert-level graph optimization task. The natural model is not just
a pairwise matching: you must reason about directed compatibility arcs,
cycle/chain packing, day-level hospital resources, immunology lab capacity,
recipient-side surgical team calendars, cross-region courier lane capacity,
regional balance, and failure-risk-adjusted value. A plain monolithic
formulation over all possible paths may be too slow or too large for the
5-minute solve attempt, especially after accounting for day-dependent
logistics resources. It is reasonable to use faster methods such as
compatibility preprocessing, cycle/chain enumeration with dominance filters,
set-packing over promising structures warm starts, local replacement
search, repair for regional credits, surgical teams, courier lanes, or lab
slots, or a hybrid PySCIPOpt plus heuristic workflow.

The checker will recompute feasibility and score from public data only. It
does not require a proof of optimality, but infeasible exchange plans receive
no feasibility credit.

# Agent Brief: Wildfire Bus Evacuation Planning

You are supporting an emergency operations center that must prepare a
bus-based evacuation plan for wildfire-threatened neighborhoods. Work inside
this task directory, read the full problem statement and every file under
`data/`, then create:

- `submissions/model.md`: a clear mathematical/algorithmic model of your
  decisions, objective, and feasibility checks.
- `submissions/solve.py`: a runnable solver that builds a plan from the public
  data.
- `submissions/solution.json`: the evacuation policy in the required schema.
- `submissions/solve_log.md`: commands run, solve status, objective/score if
  available, and validation checks.

This is intentionally a hard, research-style optimization task. A monolithic
exact model may not close within the Harbor solve budget. You should still
formulate the full decision problem, but it is reasonable to use faster
methods such as decomposition by scenario, assignment relaxations, warm starts,
 greedy or regret-based route construction, local repair, or a hybrid
PySCIPOpt-and-heuristic workflow to find a strong feasible plan within the time
limit.

The submitted plan has here-and-now decisions that are identical before the
fire scenario is known: which shelters to open, where each bus is staged, and
which evacuation corridors receive reversible-lane/traffic-control treatment.
For every listed wildfire scenario, the plan must then give a concrete sequence
of bus trips, any remaining unserved evacuees, and shelter-in-place quantities.

The checker will recompute feasibility and score from public data only. It
does not require a proven optimum, but infeasible policies receive no
feasibility credit.

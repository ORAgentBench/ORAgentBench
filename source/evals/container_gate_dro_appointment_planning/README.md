# Hidden Evaluator: Container Gate DRO Appointment Planning

The evaluator parses `solution.csv`, reconstructs first-stage appointment
quotas and yard-team placement, then checks scenario admissions, service
assignment, cumulative queues, yard-block work capacity, slot exposure limits,
reefer inspection limits, inspection-lane mix limits, shared swing-team pool
limits, scenario service commitments, class cutoffs, and end-of-day
admitted-equals-served consistency.

Feasible submissions are scored as a minimization objective: fixed quota/team
cost plus empirical expected scenario cost plus a weighted empirical CVaR tail
cost. The public problem statement describes this distributionally robust
stress rule without exposing the reference model or objective value.

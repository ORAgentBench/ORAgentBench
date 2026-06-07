# Reference Model

The reference solver uses a first-stage elective case assignment model with
binary schedule/defer and block-open decisions. It includes block span limits,
high-acuity limits, infection-control limits, anesthesia-day limits,
primary-surgeon daily workload limits, and daily shared-equipment use limits. A
deterministic post-processing step constructs planned start times that respect
block sequence, turnover, surgeon overlap, and equipment turnaround rules.

Scenario recourse variables in the compact MIP represent block overtime, idle
staffed time, ward overflow, ICU overflow, and a CVaR-style upper-tail cost
term. The hidden evaluator then recomputes the full score from the submitted
start times, including scenario-delayed room timelines and PACU time-bucket
overflow cost.

The model is intentionally compact enough for the five-minute Harbor oracle
budget but still preserves the stochastic structure of the task. The public
agent is not required to duplicate this exact formulation; a hybrid heuristic
with validation can also produce a feasible schedule.

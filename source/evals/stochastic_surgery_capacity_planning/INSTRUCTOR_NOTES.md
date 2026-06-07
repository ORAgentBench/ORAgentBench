# Instructor Notes

The task is adapted from stochastic OR/anesthesiologist scheduling and master
surgery schedule work with downstream unit integration. The instance is
synthetic and anonymized, with added operational details: pediatric-capable
rooms, cardiac monitoring, ICU-direct routing, high-acuity limits, daily
anesthesia limits, primary-surgeon calendars, planned starts, PACU time-bucket
capacity, shared specialty equipment pools with sterile turnaround,
terminal-cleaning cases, emergency arrivals, downstream bed overflow, and CVaR
tail risk.

The public prompt intentionally says that a full stochastic MIP may be tight in
five minutes and encourages a feasible-first approach. This should reward
agents that understand the model and can produce a robust heuristic or a
time-limited MIP rather than relying on hand reasoning.

# Reference Model

The reference oracle uses a deterministic-equivalent stochastic MIP.

First-stage binary variables select at most one observation window for each
request. Scenario recourse variables select contact activation, continuous GB
downlinked by request/contact, and binary delivery indicators. Cumulative memory
constraints link selected observations to scenario downlinks. Recursive battery
constraints include solar recharge, observation energy, downlink energy, battery
capacity, and reserve energy. Rolling thermal constraints combine observation
thermal loads with scenario downlink thermal loads. Ground-station antenna,
regional ingest, contact capacity, satellite action, high-slew recovery,
critical delivery, regional coverage, and delivered-value floors are enforced
directly.

The objective maximizes expected scenario profit minus first-stage observation
cost and a weighted CVaR-style tail loss. The oracle is intended to produce a
strong feasible incumbent within the benchmark time budget, not necessarily a
proven optimum.

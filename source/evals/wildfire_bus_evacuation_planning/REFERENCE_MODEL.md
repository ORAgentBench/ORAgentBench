# Reference Model

The reference oracle uses a deterministic construction heuristic rather than a
single monolithic exact model. It fixes a strong first-stage plan for shelter
openings, bus staging, and corridor treatment, then builds each scenario plan
with priority-aware route construction and capacity repair.

For each scenario, pickup sites are ordered by priority and wildfire time
pressure. The heuristic repeatedly selects a feasible bus, load, shelter, and
departure time that respects bus availability, corridor closure, shelter
capacity, wheelchair support, pet capacity, and medical backup rules. Remaining
low-priority demand is assigned to shelter-in-place or unserved quantities
within the public rules.

This mirrors the intended benchmark pressure: agents should understand the full
stochastic routing and shelter-allocation model, but may need decomposition,
repair, and heuristic routing to produce a good feasible plan within the
five-minute solve budget.

# Instructor Notes

Seed id `17` is the probabilistic two-payload allocation problem with stock,
fuel, distance, and threshold-success structure. The public task deliberately
uses a civilian disaster-recovery framing while preserving that mathematical
core.

The difficulty target is L5. The baseline medium version remains available as
`IndustryOR_17_medium`; this version adds response windows, relay-window
accessibility, aircraft sortie assignment, aircraft-payload compatibility,
period and aircraft resource caps, weather scenarios, scenario effectiveness
multipliers, per-scenario mission-probability floors, and cumulative district
service targets. The mathematical core remains a two-payload probabilistic
allocation with an at-least-k success objective, but agents must now model
fleet-period assignment and scenario-robust probability logic.

All evaluator checks correspond to public rules. Reference probabilities and
the solved allocation must stay hidden.

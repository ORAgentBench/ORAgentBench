# Wildfire Bus Evacuation Planning Eval

This hidden evaluator checks a public wildfire evacuation policy against the
medium-scale bus, shelter, corridor, and scenario instance.

The submitted artifact is `solution.json`. The evaluator validates top-level
schema, first-stage shelter/staging/contraflow decisions, scenario coverage,
bus trip sequences, time feasibility, corridor closure and capacity, shelter
resources, medical backup rules, pickup demand accounting, service floors,
fairness, and the risk-adjusted cost objective.

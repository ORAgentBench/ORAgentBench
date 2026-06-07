# Stochastic Surgery Capacity Planning Eval

This hidden evaluator checks a public elective surgery schedule against the
medium-scale stochastic surgery capacity instance.

The submitted artifact is `solution.csv` with one row per elective case. The
evaluator validates schema, IDs, assignment/defer decisions, block
compatibility, planned starts, sequencing, infection-control, primary-surgeon
availability and overlap, daily anesthesia limits, block case limits, PACU
capacity, and downstream occupancy. It then recomputes the scenario objective
from public data and returns diagnostics.

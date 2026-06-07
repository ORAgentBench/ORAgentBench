# Instructor Notes

The task is adapted from recent bus evacuation, integrated disaster routing,
and shelter-location research. The instance is synthetic and anonymized, with
wildfire-specific rule layers added for corridor closure, smoke severity,
contraflow treatment, medical backup power, wheelchair support, pet capacity,
service fairness, and CVaR-style tail risk.

The public prompt intentionally warns that an exact full-policy MIP may be too
slow in five minutes. This should reward agents that formulate the complete
problem and then use a feasible-first hybrid approach: scenario decomposition,
assignment relaxations, route construction, local repair, and validation.

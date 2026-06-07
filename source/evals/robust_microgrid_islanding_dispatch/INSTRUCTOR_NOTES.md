# Instructor Notes

This task is meant to test robust optimization modeling rather than deterministic
economic dispatch. The strongest agent solutions should notice that generator
commitment is here-and-now while most dispatch quantities are scenario recourse,
and should either solve the deterministic equivalent or use a documented
feasible-policy heuristic with scenario repair.

Key traps:

- Treating each scenario independently will usually violate the cross-scenario
  commitment rule.
- Ignoring demand-response rebound can create hidden power-balance failures in
  later hours.
- A deterministic schedule that works for the base scenario can fail islanded
  reserve, grid-forming support, EV departure energy, or emissions checks.
- The output is a complete scenario policy, not a single nominal dispatch.

No extra solver libraries are required beyond the Harbor base image's
PySCIPOpt/SCIP stack. The local authoring environment can use the `or` conda
environment for validation.

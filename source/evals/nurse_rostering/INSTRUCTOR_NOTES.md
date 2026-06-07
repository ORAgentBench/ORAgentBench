# Instructor Notes

This environment is processed from the complete public `W7-01` instance
released with Ceschia et al. (2023). It preserves real nurses, contracts,
shifts, skills, coverage requirements, and fixed absences:

- skill-dependent shift coverage,
- augmented multi-skill Early coverage for general, charge, and medication
  roles,
- standard and nonstandard nurse abilities,
- contract history-style work-pattern rules,
- source long-rest, recovery-day, and period run-length rules,
- hard/soft preassignments,
- preferences,
- incompatibilities,
- charge-capable coverage rules,
- late/weekend fairness penalties,
- team composition penalties,
- rest and forbidden shift successions.

Use `scripts/solve_reference.py` to generate a benchmark solution and
`scripts/evaluate_solution.py` to score submissions. The reference solver
defaults to `SCIP relative gap = 0.0005`.

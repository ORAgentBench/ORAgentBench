# Instructor Notes

This task expands the id 96 steel-pipe cutting-stock seed while keeping its
central modeling challenge: selecting a small set of cutting patterns under
piece-count, remnant, and frequency-surcharge rules.

The added modeling burden is intentionally L3 near L4 rather than full hard:
agents need pattern generation over a larger 9-size, 7-lot, 4-shift instance,
binary activation, rank-prefix accounting, lot/finish compatibility, and
shift-capacity coupling, but a direct aggregate MIP with generated patterns
should produce feasible incumbents within the benchmark budget.

The evaluator checks all public rules from the data files and computes the same
objective used by the reference solver. It does not expose the reference
objective through public task files.

# Robust Microgrid Islanding Dispatch Eval

Hidden evaluator for the Harbor task `robust_microgrid_islanding_dispatch`.

The checker reads the public CSV data, validates a scenario recourse policy,
recomputes power balance and operating feasibility, and scores the expected plus
CVaR-style robust microgrid operating cost. The reference solver uses a native
PySCIPOpt deterministic-equivalent MILP.

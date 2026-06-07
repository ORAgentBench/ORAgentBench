# Disaster Relief Prepositioning Eval

Hidden evaluator for the Harbor task `disaster_relief_prepositioning`.

The checker reads the public CSV data, validates the submitted first-stage and
scenario-recouse policy, recomputes feasibility, and scores the expected plus
tail-risk relief cost. The reference solver uses a deterministic-equivalent
PySCIPOpt MILP.

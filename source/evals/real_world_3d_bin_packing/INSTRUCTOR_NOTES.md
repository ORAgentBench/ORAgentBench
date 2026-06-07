# Instructor Notes

## Source Choice

The source paper reports 12 instances, with sizes between 38 and 53 packages.
The user requested a real, moderate-size instance and the smallest size if all
instances are large. `3dBPP_11` and `3dBPP_12` are both smallest at 38 cases.
`3dBPP_11` is used here because Fig. 1 of the open-access article exposes the
complete instance table and all rule metadata.

## Hidden Evaluation

The public agent environment contains no evaluator. Use:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/real_world_3d_bin_packing/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

The evaluator checks only observable solution properties, not the agent's
modeling approach:

- all 38 cases are assigned exactly once,
- chosen dimensions are legal axis-aligned rotations,
- bin boundaries are respected,
- same-bin cases do not overlap,
- bin weights do not exceed 800,
- item 0/3/8 positive affinities are satisfied,
- item 7/9 incompatibility is satisfied,
- q=6 heavy-below rules are satisfied for same-bin cases.
- non-floor cases have enough footprint support underneath,
- fragile cases and low-load-bearing cases are not overloaded,
- later-stop cases do not block access to earlier-stop cases from the high-y
  unloading door.

## Reference Solver

`scripts/solve_reference.py` is a SCIP MILP and defaults to
`SCIP relative gap = 0.0005`. It can be expensive relative to the small data size because
the full 3D disjunctive non-overlap model has many pairwise binary variables.
It is included as a reference formulation. Blind agent submissions should still
be instructed to build and solve their model with `PySCIPOpt`; the evaluator only
checks the observable packing solution.

The added warehouse handling rules are intentionally phrased in natural
language in the public prompt. The hidden evaluator applies those rules to the
submitted coordinates; agents should not receive a math-ready formulation of
the support, crushing, and unloading-access checks.

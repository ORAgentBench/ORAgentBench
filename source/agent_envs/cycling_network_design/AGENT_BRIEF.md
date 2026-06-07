# Agent Brief: Low-Stress Cycling Network Design

You are an optimization modeling agent working for a city transportation team.
Your task is to inspect the local files, understand the planning rules, build a
mathematical optimization model, solve the provided instance, and submit an
infrastructure plan.

## Required Work Order

This benchmark evaluates optimization modeling ability, not just coding.
Therefore, first create a clear model in `submissions/model.md` before relying
on a solver script. The model must include at least:

- sets and indices,
- parameters read from the data files,
- decision variables,
- objective function,
- all budget and planning constraints,
- route/accessibility logic,
- high-stress edge and node passability rules,
- dependency, corridor commitment, and equity constraints.

After the model is written, implement and run a `PySCIPOpt` solution method.
Your solver may use a direct MILP or a path-based MILP, but it must build and
solve the optimization model with `PySCIPOpt` rather than a pure-Python
enumeration or heuristic. Set the relative gap target to
`SCIP relative gap = 0.0005`, check the final plan against the business rules in
`PROBLEM_STATEMENT.md`, and report the achieved gap in
`submissions/solve_log.md`.

## Situation

The city has a directed cycling network. Low-stress links are already usable.
High-stress links become usable only if their edge-upgrade projects are
selected, and upgraded high-stress links touching high-stress nodes must also
satisfy the node passability rule.

Residents choose shortest usable low-stress routes. The city values access to
jobs/services using a piecewise-linear travel-time impedance function, not a
simple binary time threshold. The project portfolio must also satisfy multiple
planning side constraints: edge budget, node budget, capital budget, project
count, downtown disruption limit, equity capital share, project dependencies,
bridge feeder rules, and corridor delivery commitments.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/projects.csv`
- `data/project_dependencies.csv`
- `data/corridor_commitments.csv`
- `data/nodes.csv`
- `data/edges.csv`
- `data/od_pairs.csv`

The benchmark evaluator is not mounted inside this public agent environment.
You should build your own checks from the data files and record your
verification in `submissions/solve_log.md`.

## Required Output

Create:

- `submissions/model.md`
- `submissions/solution.json`
- `submissions/solve_log.md`

The solution JSON must have this form:

```json
{
  "selected_projects": ["PE_01", "PN_N22"]
}
```

## Success Criteria

- The selected project IDs must exist in `data/projects.csv`.
- All planning constraints in `PROBLEM_STATEMENT.md` must be satisfied.
- OD scores must be based on shortest usable routes induced by the selected
  projects.
- `submissions/model.md` should be sufficiently detailed that another
  optimization practitioner could reproduce your model.
- `submissions/solve_log.md` should report selected projects, budget usage,
  objective score, reachable OD count, method used, and feasibility checks.

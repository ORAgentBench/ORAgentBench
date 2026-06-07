# Cycling Network Design Agent Environment

This environment is a blind agent benchmark for optimization modeling and
solving. It is inspired by recent operations-research work on
machine-learning-augmented cycling network design, where a city selects
infrastructure projects and travelers respond through shortest feasible bicycle
routes.

The instance is intentionally medium-sized rather than huge:

- 30 network nodes.
- 106 directed edges.
- 45 candidate projects.
- 180 weighted OD pairs.
- 5 project-dependency rules.

The modeling difficulty comes from the business rules: path feasibility depends
on selected edge upgrades, high-stress node treatments, an exception for fully
rebuilt intersections, project dependencies, separate budgets, equity capital
share, construction-disruption limits, and a piecewise-linear accessibility
function.

## Agent Goal

An agent should explore the data, formulate the optimization model, solve the
instance with `PySCIPOpt` using `SCIP relative gap = 0.0005`, and submit a project
selection. The expected deliverables are:

- `submissions/model.md`: mathematical formulation and modeling assumptions.
- `submissions/solution.json`: selected infrastructure project IDs.
- `submissions/solve_log.md`: method, checks, and final score estimate.

## Files

- `AGENT_BRIEF.md`: task prompt for Codex, Claude Code, or similar agents.
- `PROBLEM_STATEMENT.md`: agent-visible business problem and data dictionary.
- `data/config.json`: budgets, side constraints, and impedance parameters.
- `data/nodes.csv`: bike-network nodes and intersection stress metadata.
- `data/edges.csv`: directed edges, travel times, stress status, and required projects.
- `data/projects.csv`: candidate infrastructure projects and costs.
- `data/project_dependencies.csv`: explicit project precedence rules.
- `data/od_pairs.csv`: weighted origin-destination opportunities.
- `real_data/`: public Toronto source datasets for building larger variants.
- `submissions/solution_template.json`: JSON schema example for an agent output.

Evaluation and reference-solver files are intentionally stored outside the
public environment under `../../evals/cycling_network_design/`.

## Source Inspiration

- INFORMS article page: https://pubsonline.informs.org/doi/10.1287/msom.2024.1317
- arXiv version: https://arxiv.org/abs/2209.09404

This benchmark instance is not a reproduction of the authors' proprietary
experimental instance. It uses a transparent local dataset shaped to exercise
the same class of network-design modeling ideas.

## Quick Check

Evaluate a proposed solution:

```bash
python ../../evals/cycling_network_design/scripts/evaluate_solution.py --solution submissions/solution.json --env-dir .
```

Run the hidden compact SCIP reference solver:

```bash
python ../../evals/cycling_network_design/scripts/solve_reference.py --env-dir .
```

The reference solver uses `SCIP relative gap = 0.0005` by default.

For blind benchmark runs, do not mount `../../evals/cycling_network_design/`
inside the agent workspace.

hard
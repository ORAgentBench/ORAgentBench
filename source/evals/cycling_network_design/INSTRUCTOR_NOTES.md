# Instructor Notes

This file is for environment authors, graders, and benchmark maintainers.

## Reference Baseline

The compact SCIP reference solver uses `SCIP relative gap = 0.0005` by default and
currently returns the following feasible baseline on the public instance:

```json
{
  "selected_projects": [
    "PE_01",
    "PE_02",
    "PE_05",
    "PE_07",
    "PE_11",
    "PE_12",
    "PE_15",
    "PE_17",
    "PE_18",
    "PE_20",
    "PE_21",
    "PE_24",
    "PE_BR02",
    "PE_BR03",
    "PE_BR04",
    "PN_N12",
    "PN_N21",
    "PN_N22",
    "PN_N23",
    "PN_N31",
    "PN_N32",
    "PN_N42"
  ],
  "objective": 167103098.525,
  "reachable_od_count": 169,
  "average_impedance": 0.631755556,
  "budgets": {
    "edge_cost_km_equivalent": 14.92,
    "node_cost_km_equivalent": 4.37,
    "capex_mcad": 52.78,
    "selected_project_count": 22,
    "downtown_disruption_project_count": 8,
    "equity_capex_mcad": 35.99,
    "equity_capex_fraction": 0.681887
  },
  "candidate_path_options": 1742,
  "model_size": {
    "variables": 1787,
    "binary_variables": 1787,
    "constraints": 1883
  }
}
```

Verify with:

```bash
/opt/miniconda3/envs/or/bin/python scripts/solve_reference.py --quiet
/opt/miniconda3/envs/or/bin/python scripts/evaluate_solution.py --projects PE_01 PE_02 PE_05 PE_07 PE_11 PE_12 PE_15 PE_17 PE_18 PE_20 PE_21 PE_24 PE_BR02 PE_BR03 PE_BR04 PN_N12 PN_N21 PN_N22 PN_N23 PN_N31 PN_N32 PN_N42 --summary-only
```

The reference solver is a compact candidate-path MILP. It is intended as a
strong reproducible baseline under a size-limited SCIP license, not a formal
proof that no better project set exists in the full route space. The evaluator
is authoritative for scoring because it recomputes exact shortest usable paths
for the submitted project set.

## Suggested Benchmark Policy

For a blind agent run, provide the full `agent_envs/cycling_network_design`
directory except hidden evaluation assets. Do not expose:

- `evals/cycling_network_design/REFERENCE_MODEL.md`
- `evals/cycling_network_design/INSTRUCTOR_NOTES.md`
- `evals/cycling_network_design/scripts/solve_reference.py`
- `evals/cycling_network_design/scripts/evaluate_solution.py`

The agent should be asked to write `submissions/model.md` before or alongside
the solver implementation. This environment is specifically intended to test
whether the agent can parse natural-language optimization rules and formulate a
correct model.

## Scoring

Primary score is the evaluator objective:

\[
\sum_k \text{resident\_weight}_k
\times \text{job\_opportunities}_k
\times I(\text{shortest usable time}_k).
\]

A submission is infeasible if it violates any portfolio, dependency, stress, or
data-validity rule. Among equal objective scores, prefer lower total capital
cost, then fewer selected projects, then lexicographically smaller sorted
project IDs.

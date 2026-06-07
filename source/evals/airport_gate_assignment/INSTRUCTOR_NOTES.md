# Instructor Notes

This file is for benchmark authors, graders, and maintainers. Do not expose it
to blind agents.

## Source Rationale

The task combines the gate-assignment benchmark tradition from recent EJOR
airport gate-assignment work with the integrated airside-landside capacity
perspective from the 2021 Schiphol flight-to-gate assignment paper.

## Blind-Run Policy

Provide the full `agent_envs/airport_gate_assignment` directory except any
solved submission artifacts. Do not expose:

- `evals/airport_gate_assignment/REFERENCE_MODEL.md`
- `evals/airport_gate_assignment/INSTRUCTOR_NOTES.md`
- `evals/airport_gate_assignment/DIFFICULTY_ANALYSIS.md`
- `evals/airport_gate_assignment/scripts/solve_reference.py`
- `evals/airport_gate_assignment/scripts/evaluate_solution.py`

The agent should write `submissions/model.md` before coding. This environment
is intended to catch agents that model only gate non-overlap while ignoring
landside capacity, remote stands, adjacent/MARS stand safety, aircraft
rotations, handler capacity, or connection walking.

## Validation Commands

```bash
/opt/miniconda3/envs/or/bin/python evals/airport_gate_assignment/scripts/solve_reference.py --env-dir agent_envs/airport_gate_assignment --output /private/tmp/airport_gate_assignment_reference_solution.csv --quiet --time-limit 120
/opt/miniconda3/envs/or/bin/python evals/airport_gate_assignment/scripts/evaluate_solution.py --solution /private/tmp/airport_gate_assignment_reference_solution.csv --env-dir agent_envs/airport_gate_assignment --summary-only
```

Remove generated `submissions/solution.csv` before packaging a blind agent
environment.

## Reference Baseline

A reference run currently solves to proven optimality:

```json
{
  "feasible": true,
  "score": 50131.6,
  "gate_assignments": 18,
  "apron_assignments": 2,
  "objective_terms": {
    "connection_walk": 2735.6,
    "remote": 5452.0,
    "taxi": 1712.0,
    "walking": 40232.0
  },
  "model_size": {
    "variables": 638,
    "binary_variables": 638,
    "constraints": 2683
  },
  "mip_gap": 0.0
}
```

This optimum is hidden and must not be copied into `agent_envs/`.

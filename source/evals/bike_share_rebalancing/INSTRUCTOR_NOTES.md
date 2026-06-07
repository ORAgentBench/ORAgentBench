# Instructor Notes

This file is for benchmark authors, graders, and maintainers. Do not expose it
to blind agents.

## Source Rationale

The environment is inspired by Liu, Chen, and Sun's 2024 INFORMS Journal on
Computing work on static rebalancing for Citi Bike. The full source problem is
too large for a compact agent benchmark, so this task uses a scaled,
anonymized, fully checkable operating slice.

## Blind-Run Policy

Provide the full `agent_envs/bike_share_rebalancing` directory except any solved
submission artifacts. Do not expose:

- `evals/bike_share_rebalancing/REFERENCE_MODEL.md`
- `evals/bike_share_rebalancing/INSTRUCTOR_NOTES.md`
- `evals/bike_share_rebalancing/scripts/solve_reference.py`
- `evals/bike_share_rebalancing/scripts/evaluate_solution.py`

The agent should write `submissions/model.md` before coding. This environment
is intended to catch agents that model only station inventory while ignoring
route sequencing, two bike types, e-bike rack capacity, first-wave inventory,
shared curb conflicts, service timing, or depot stock.

## Validation Commands

```bash
/opt/miniconda3/envs/or/bin/python evals/bike_share_rebalancing/scripts/solve_reference.py --quiet --time-limit 120
/opt/miniconda3/envs/or/bin/python evals/bike_share_rebalancing/scripts/evaluate_solution.py --solution agent_envs/bike_share_rebalancing/submissions/solution.csv --env-dir agent_envs/bike_share_rebalancing --summary-only
```

Remove generated `submissions/solution.csv` before packaging a blind agent
environment.

## Reference Baseline

A 120-second reference run currently returns a feasible zero-imbalance plan:

```json
{
  "feasible": true,
  "score": 1594.66,
  "used_vehicles": 3,
  "total_stops": 16,
  "objective_terms": {
    "classic_shortage": 0.0,
    "classic_surplus": 0.0,
    "dispatch": 240.0,
    "ebike_shortage": 0.0,
    "ebike_surplus": 0.0,
    "handling": 316.96,
    "travel": 1037.7
  },
  "model_size": {
    "variables": 1407,
    "binary_variables": 927,
    "integer_variables": 192,
    "constraints": 5560
  }
}
```

The run may stop with a nontrivial MIP gap because the compact routing model's
bound is loose. Treat the recorded value as a reproducible feasible baseline,
not as a certified optimum.

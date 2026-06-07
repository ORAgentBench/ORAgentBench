# Instructor Notes

This file is for benchmark authors, graders, and maintainers. Do not expose it
to blind agents.

## Reference Baseline

The reference solver uses a time-indexed candidate-start MILP with 15-minute
start times and `SCIP relative gap = 0.0005`. The public instance is intentionally
moderate but not tiny: 66 cases, 5 days, 4 rooms, shared equipment, shared
anesthesia pods, PACU bands, protected room windows, paired cases, and
cleanliness sequencing.

A 180-second reference run currently returns a feasible baseline:

```json
{
  "feasible": true,
  "score": 29436.285,
  "scheduled_cases": 62,
  "postponed_cases": 4,
  "scheduled_required_cases": 61,
  "total_room_minutes": 8272.6,
  "objective_terms": {
    "avoidable_room_gap": 665.2,
    "early_placement": 595.0,
    "late_first_case": 795.0,
    "overtime": 9632.4,
    "overtime_risk": 3458.685,
    "postponement": 7500.0,
    "preferred_room_miss": 320.0,
    "target_lateness": 5700.0,
    "team_room_switching": 770.0
  },
  "model_size": {
    "variables": 12585,
    "binary_variables": 12585,
    "constraints": 91446
  }
}
```

The 180-second run may stop with a nontrivial MIP gap. Treat it as a
reproducible feasible baseline, not a proof of optimality.

Verify with:

```bash
/opt/miniconda3/envs/or/bin/python evals/german_or_scheduling/scripts/solve_reference.py --quiet --time-limit 180
/opt/miniconda3/envs/or/bin/python evals/german_or_scheduling/scripts/evaluate_solution.py --solution agent_envs/german_or_scheduling/submissions/solution.csv --env-dir agent_envs/german_or_scheduling --summary-only
```

Remove the generated public `submissions/solution.csv` before packaging a blind
agent environment.

## Suggested Blind-Run Policy

Provide the full `agent_envs/german_or_scheduling` directory except any solved
submission artifacts. Do not expose:

- `evals/german_or_scheduling/REFERENCE_MODEL.md`
- `evals/german_or_scheduling/INSTRUCTOR_NOTES.md`
- `evals/german_or_scheduling/DIFFICULTY_ANALYSIS.md`
- `evals/german_or_scheduling/scripts/solve_reference.py`
- `evals/german_or_scheduling/scripts/evaluate_solution.py`

The agent should be asked to write `submissions/model.md` before coding. This
environment is specifically designed to test whether the agent can infer a
correct optimization model from coordinator-style operating-room language.

## Scoring

The evaluator first checks feasibility. Infeasible schedules do not receive a
numeric score. Among feasible schedules, lower score is better. Score includes
postponement, clinical timing drift, overtime, robust overtime risk, large room
gaps, late first starts, preferred-room misses, and team room-switching.

The public statement deliberately avoids publishing the exact scoring weights.


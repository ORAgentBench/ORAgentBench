# Railway Disruption Recovery Eval

Hidden evaluator for `railway_disruption_recovery`.

The evaluator parses `solution.json`, reconstructs the corridor route for each
train, checks disruption-window avoidance, segment headways, platform
occupancy, rolling-stock chainability, and passenger connections, then computes
the recovery objective.

Use:

```bash
python scripts/solve_reference.py --env-dir ../../agent_envs/railway_disruption_recovery --output /private/tmp/railway_disruption_recovery_solution.json
python scripts/evaluate_solution.py --solution /private/tmp/railway_disruption_recovery_solution.json --env-dir ../../agent_envs/railway_disruption_recovery
```

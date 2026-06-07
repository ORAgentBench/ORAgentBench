# Sterile Processing Robust Schedule Eval

Hidden evaluator for `sterile_processing_robust_schedule`.

The evaluator parses `solution.csv`, validates the common OR case schedule and
scenario-specific SPD recourse rows, then recomputes the objective from public
data only. It checks room compatibility and overlap, tray coverage, regular
inventory over time, dirty-source availability, washer/assembly/sterilizer
capacity and sequencing, case-cart route timing, sterile elevator capacity
windows, loaner vendor limits, emergency-cycle limits, and scenario risk cost.

Expected source-side validation:

```bash
python source/evals/sterile_processing_robust_schedule/scripts/solve_reference.py \
  --env-dir source/agent_envs/sterile_processing_robust_schedule \
  --output /private/tmp/sterile_processing_robust_schedule_solution.csv
python source/evals/sterile_processing_robust_schedule/scripts/evaluate_solution.py \
  --solution /private/tmp/sterile_processing_robust_schedule_solution.csv \
  --env-dir source/agent_envs/sterile_processing_robust_schedule
```

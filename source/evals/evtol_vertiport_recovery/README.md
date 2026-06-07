# eVTOL Vertiport Recovery Eval

Hidden evaluator for the `evtol_vertiport_recovery` ORAgentBench task.

The evaluator parses `solution.csv`, verifies the first-stage accepted request
set and every scenario schedule, then computes risk-adjusted expected profit.
It reconstructs aircraft location/SOC over time and checks grouped requests,
standby windows, emergency reserves, corridor metering, capacity, energy, and
service rules. It is deterministic and uses only the public data packet.

Run locally:

```bash
python scripts/solve_reference.py \
  --env-dir ../../agent_envs/evtol_vertiport_recovery \
  --output /private/tmp/evtol_vertiport_recovery_solution.csv

python scripts/evaluate_solution.py \
  --env-dir ../../agent_envs/evtol_vertiport_recovery \
  --solution /private/tmp/evtol_vertiport_recovery_solution.csv
```

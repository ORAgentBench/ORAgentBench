# Green Port Berth Planning Evaluator

This hidden evaluator validates a Harbor-scale integrated berth allocation,
quay-crane assignment, and shore-power planning task.

It checks the public solution schema, vessel and berth IDs, start-hour and
crane-count domains, berth compatibility, berth conflicts, crane-pool capacity,
shore-power reach/outage/capacity, connector conflicts and switch buffers,
tide windows, tug/channel windows, hazardous separation, phased yard-block
reefer and move-rate capacity, adjacent crane interference, crane repositioning
buffers, and service-level commitments. It recomputes the cost from public data
and the submitted decisions.

Run locally from the ORAgentBench source tree:

```bash
python source/evals/green_port_berth_planning/scripts/solve_reference.py \
  --env-dir source/agent_envs/green_port_berth_planning \
  --output /private/tmp/green_port_berth_planning_solution.csv \
  --time-limit 300 --mip-gap 0.0005 --quiet

python source/evals/green_port_berth_planning/scripts/evaluate_solution.py \
  --env-dir source/agent_envs/green_port_berth_planning \
  --solution /private/tmp/green_port_berth_planning_solution.csv
```

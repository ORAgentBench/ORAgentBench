# Flood Relief Multimodal Routing Eval

Hidden evaluator for `flood_relief_multimodal_routing`.

The evaluator parses the submitted route and delivery rows, checks truck,
drone, and boat feasibility from public data, reconstructs synchronized
service timing at each truck stop, and returns the combined completion-time and
weighted-lateness objective.

Use:

```bash
python scripts/solve_reference.py --env-dir ../../agent_envs/flood_relief_multimodal_routing --output /private/tmp/flood_relief_multimodal_routing_solution.csv
python scripts/evaluate_solution.py --solution /private/tmp/flood_relief_multimodal_routing_solution.csv --env-dir ../../agent_envs/flood_relief_multimodal_routing
```

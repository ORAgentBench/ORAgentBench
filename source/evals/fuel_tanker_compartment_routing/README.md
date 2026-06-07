# Fuel Tanker Compartment Routing Eval

Hidden evaluator for the `fuel_tanker_compartment_routing` Harbor task.

The public problem is a rich single-day fuel distribution CVRP with heterogeneous multi-compartment tankers, station time windows, terminal loading slots and bays, hose-family cleanout buffers, access restrictions, same-trip product rules, and middle-rear-front unloading precedence.

Expected artifact: `/app/submissions/solution.json`.

Run locally:

```bash
python scripts/solve_reference.py --env-dir ../../agent_envs/fuel_tanker_compartment_routing --output /private/tmp/fuel_tanker_compartment_routing_solution.json
python scripts/evaluate_solution.py --env-dir ../../agent_envs/fuel_tanker_compartment_routing --solution /private/tmp/fuel_tanker_compartment_routing_solution.json
```

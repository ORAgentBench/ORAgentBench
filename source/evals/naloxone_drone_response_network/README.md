# Naloxone Drone Response Network Eval

Hidden evaluator for the Harbor task `naloxone_drone_response_network`.

The evaluator parses `solution.csv`, validates base activation rows and
scenario-zone dispatch rows, reconstructs drone reachability, scenario
queueing, kit reserves, ground fallback capacity, regional staffing, backup
coverage, controlled air-corridor use, and equity commitments from public data,
then reports a minimization objective with response, tail-risk, mortality,
equity, fallback, and cost terms.

Run:

```bash
python scripts/solve_reference.py --env-dir ../../agent_envs/naloxone_drone_response_network --output /private/tmp/naloxone_drone_response_network_solution.csv
python scripts/evaluate_solution.py --env-dir ../../agent_envs/naloxone_drone_response_network --solution /private/tmp/naloxone_drone_response_network_solution.csv
```

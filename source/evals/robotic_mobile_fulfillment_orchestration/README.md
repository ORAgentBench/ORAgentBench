# Robotic Mobile Fulfillment Orchestration Eval

Hidden evaluator for the `robotic_mobile_fulfillment_orchestration` Harbor task.
The evaluator parses the public long-table CSV, reconstructs pod visits, picks,
robot charge sessions, inventory use, order completion, resource conflicts,
battery trajectories, robot maintenance downtime, promise-group spread, and the
weighted operating objective.

The public problem is deterministic over frozen synthetic data. No live data or
internet access is required.

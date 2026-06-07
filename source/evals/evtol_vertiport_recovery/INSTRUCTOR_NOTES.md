# Instructor Notes: eVTOL Vertiport Recovery

This task is based on recent UAM/eVTOL operations literature: integrated flight
and charging schedules, multi-vertiport fleet scheduling under uncertainty, and
noise-aware eVTOL operations. The public data is synthetic and fixed.

Important benchmark features:

- The accepted request set is first-stage and must be feasible in every listed
  scenario.
- Scenario schedules are detailed aircraft policies, not aggregate flows.
- The evaluator independently reconstructs aircraft location, SOC, charging,
  route timing, pad/corridor/charger/grid/noise capacities, request service,
  service floors, and risk-adjusted profit.
- Coordinated request groups, aircraft standby windows, emergency reserve
  checkpoints, and corridor metering controls are public-data rules and are
  checked directly from the submitted schedule.
- The reference solver is a heuristic oracle with no optimality proof. This is
  deliberate: a direct full MIP is plausible but likely too slow for the
  intended benchmark budget unless the agent uses a strong formulation,
  decomposition, warm start, or repair heuristic.

Public docs disclose every hard rule enforced by the evaluator. Hidden files do
not add extra business rules.

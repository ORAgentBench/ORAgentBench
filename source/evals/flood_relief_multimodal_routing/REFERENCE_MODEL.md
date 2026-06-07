# Reference Model

This task is intentionally calibrated as a Hard/L5 routing-and-synchronization
benchmark. A monolithic exact model is possible in principle but is not the
preferred reference path for the benchmark budget.

The reference solver uses a constructive matheuristic-style workflow:

1. Build feasible service candidates for each shelter from the public truck,
   drone, and boat data.
2. Construct an initial plan by assigning dry shelters to truck service and
   flooded shelters to their lowest-cost feasible drone or boat option.
3. Select the truck stops implied by those assignments.
4. Route the truck with shortest-path travel times, nearest-neighbor insertion,
   and 2-opt improvement.
5. Group boat deliveries by launch ramp into capacity-feasible ordered trips.
6. Run local assignment exchanges across feasible mode/launch choices, keeping
   changes that improve the hidden evaluator objective.

The evaluator, not the construction heuristic, is the source of truth for
feasibility and objective value.

# Instructor Notes

This task is adapted from recent electric-bus charging scheduling literature,
especially models that combine time-varying electricity prices, limited depot
charging resources, grid-capacity limits, and switching or continuity concerns.

The public task should test whether an agent can infer a joint bus assignment
and time-indexed charging model from operations prose. The evaluator
deliberately recomputes block coverage, battery state, charging-curve limits,
crew flows, and all resource loads from the submitted schedule rather than
trusting solver logs.

Important integrity points:

- Public files disclose every hard feasibility rule enforced by the evaluator.
- The hidden evaluator contains no extra compatibility, energy, or cost rule not
  stated in the public problem packet.
- The Harbor oracle invokes `solve_reference.py`; it does not copy an incumbent
  solution.
- The instance is synthetic and pinned, so no live API or proprietary transit
  source is required.

Expected difficulty modes:

- Greedy low-price charging can miss departure reserves because chargers and
  feeders are scarce before the morning pullout.
- Keeping the original block-to-bus pairing is not possible because the public
  blocks are no longer preassigned; route-group eligibility and overlapping
  duty windows must be modeled.
- Ignoring the pre-trip buffer can create apparently cheap but infeasible block
  assignments and charge windows.
- Ignoring SOC tapering can produce high-power top-ups near the target end
  energy that are rejected by the evaluator.
- Ignoring plug/unplug crew capacity can produce too many session starts around
  the lowest-price hours.
- Ignoring minimum stable charger power or minimum session duration can produce
  fractional one-hour top-ups rejected by the evaluator.
- Treating all chargers as interchangeable misses plug-family and outage rules.

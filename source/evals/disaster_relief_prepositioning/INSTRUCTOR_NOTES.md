# Instructor Notes

This task is intended to test stochastic programming translation rather than a
single deterministic transportation model. A strong solution should recognize
the first-stage/second-stage split, keep inventory nonanticipative across
scenarios, and model scenario-period recourse with finite fleet resources.

Common failures:

- Treating stock as scenario-specific inventory rather than a first-stage
  pre-positioning decision.
- Ignoring warehouse usable fractions or disrupted lane capacities.
- Shipping medical kits from non-cold-chain warehouses or non-cold-chain fleet.
- Collapsing the three response periods into a single aggregate delivery plan.
- Ignoring fleet trip capacities when assigning period shipments.
- Satisfying demand balance while violating service floors or critical-zone
  fairness.
- Producing a deterministic average-demand plan with no scenario recourse.

The public docs intentionally describe rules in operations prose. The hidden
evaluator should remain the source of truth for exact feasibility and score
recomputation.

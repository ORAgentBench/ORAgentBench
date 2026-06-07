# Instructor Notes

This task is adapted from recycling literature on uncertain feedstock quality and robust/stochastic recycling planning, but the final benchmark is deliberately a different MRF sorting-shift problem. The paper-level routing and facility-location structures were replaced by line-opening, labor, QC, and buyer-contract recourse rules.

The intended agent challenge is not discovering an exotic algorithm. A correct direct MIP should be possible, but a naive all-eligible integer formulation can take long enough that filtering, a greedy warm start, or restricted solve is useful. Feasibility failures usually come from missing first-stage rows, ignoring wet-stream eligibility, missing priority processing floors, or overselling recovered clean commodity.

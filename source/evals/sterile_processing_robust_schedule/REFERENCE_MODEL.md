# Reference Model Notes

The reference solution is a deterministic matheuristic-style policy rather than
a monolithic exact model. It is intentionally written as an executable oracle
that derives a schedule from public data.

High-level structure:

- Sort cases by clinical priority, target start, and cancellation penalty.
- Assign each case to the compatible OR with the best delay/overtime score,
  deferring cases that would violate hard delay or overtime bounds.
- Improve that initial case plan with evaluator-in-the-loop neighborhood
  search: add unscheduled cases, reschedule scheduled cases, swap one case for
  another, and occasionally remove two scheduled cases to create enough space
  for a higher-value insertion. The search uses fixed random seeds and a
  time-limit guard, so it remains reproducible while avoiding a shallow greedy
  incumbent.
- Run a destroy-and-repair pass over the best incumbent by temporarily removing
  low-value scheduled cases, greedily reinserting a stronger case mix, and then
  returning to randomized local repair when time remains. Each phase keeps the
  best evaluator-feasible incumbent, so later perturbations cannot degrade the
  reference answer.
- For every scenario, simulate the surgical day chronologically.
- Choose route-feasible cart departures with an elevator-level capacity
  assignment rather than a one-case-at-a-time greedy rule, so overlapping
  delivery windows are used consistently.
- Maintain regular sterile inventory by tray type, plus future ready events
  from reprocessed batches.
- Before each case's cart departs, allocate regular inventory first, then
  eligible checked loaners, then limited emergency sterilization.
- Schedule selected dirty returns and initial dirty trays through earliest
  feasible washer, skilled assembly station, and compatible sterilizer.
- Emit one public `solution.csv` containing common `case` rows and
  scenario-specific `cart`, `tray`, and `batch` rows.

The hidden evaluator is the source of truth for feasibility and scoring. The
oracle reports `best_bound: null`, so Harbor quality scoring uses the existing
fallback formula against the reference objective.

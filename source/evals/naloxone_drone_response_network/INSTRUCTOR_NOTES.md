# Instructor Notes

This task is based on Lejeune and Ma (2024), "Drone-Delivery Network for Opioid
Overdose: Nonlinear Integer Queueing-Optimization Models and Methods,"
Operations Research. The public benchmark uses synthetic city data and adds
equity, airspace exception, ground fallback, kit reserve, and staffing layers.

Difficulty intent:

- Facility location and fleet sizing interact with scenario dispatch and
  queueing congestion.
- No-fly and severe-weather scenarios force policy recourse instead of a single
  static coverage assignment.
- High-priority zones need backup drone bases, which prevents a simple nearest
  base solution.
- Air-corridor capacities and weather-hardening rules make dispatch choices
  scenario-coupled across zones, so even distance-feasible assignments can fail
  when too much demand uses the same controlled corridor.
- Equity shares are demand-weighted and scenario-dependent, so a low-cost plan
  can be feasible by distance but fail public-health commitments.
- A direct deterministic-equivalent MIP is plausible but likely needs
  reformulation, decomposition, warm starts, or heuristics to get a good answer
  quickly.

Expected failure modes include overloaded bases, missing backup bases, excessive
ground fallback in flyable scenarios, under-staged kits, and public docs being
read as a simple covering problem rather than a stochastic queueing policy.

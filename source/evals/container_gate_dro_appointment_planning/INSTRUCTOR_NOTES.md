# Instructor Notes

This task is intended to test robust/stochastic modeling skill rather than
recognition of a standard routing or assignment template. The difficult parts
are:

- separating nonanticipative quota/team decisions from scenario-specific admit
  and service decisions;
- writing a compact cumulative-flow queue model that permits delayed service
  but rejects service before admission;
- enforcing practical terminal rules such as reefer inspections, hazmat/rail
  cutoffs, customs exam backlog handling, inspection-lane mix limits, shared
  swing-team pools, drayage exposure caps, quota ramping, and scenario yard
  productivity;
- producing a complete long-table scenario policy rather than only a first-stage
  plan;
- managing solver time with eligibility filtering, good incumbents, or
  decomposition/repair if a direct MIP struggles.

The data is synthetic and paper-adapted. It intentionally avoids copying a
published instance.

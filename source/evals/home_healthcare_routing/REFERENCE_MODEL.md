# Reference Model: Home Healthcare Routing and Scheduling

The hidden reference solver uses a compact mixed-integer routing and scheduling
model.

## Sets

- `C`: caregivers.
- `P`: patients.
- `J`: patient-service jobs created from the source UHHC required-service
  records.
- `J_c`: jobs that caregiver `c` can perform.
- `L`: lunch jobs for caregivers with a lunch expectation.
- `K`: portable equipment kits.
- `H`: local clinical handoff rows.
- `R`: kit restock rules.
- `G`: caregiver prior-day recovery rows.

## Variables

- `served[p]` binary: whether patient `p` is accepted.
- `assign[j,c]` binary: whether caregiver `c` performs job `j`.
- `start[j]` continuous: service start time.
- `lunch[c]` binary and `lunch_start[c]` continuous for lunch events.
- `restock[c,k]` binary and `restock_start[c,k]` continuous for depot restock
  events for affected caregiver-kit pairs.
- `arc[c,i,j]` binary: route ordering over start, job/lunch, and end nodes for
  each caregiver.
- `patient_caregiver[p,c]` binary: whether caregiver `c` visits patient `p`.
- `tardiness[j]`, `highest_tardiness`, `extra_time[c]`, `idle_time[c]`, and
  `max_idle_time` continuous scoring variables.

## Objective

Minimize the weighted score assembled from the instance metadata and local
policy tables:

- travel time,
- total waiting time,
- total tardiness and highest tardiness,
- overtime,
- maximum caregiver idle time,
- caregiver-preference misses,
- skipped optional patients,
- missed lunch breaks.

The evaluator remains the final scoring source; the reference objective mirrors
the evaluator's weighted route components.

## Main Constraints

- Mandatory patients are served; optional patients are either skipped or have
  all requested services served.
- Each accepted patient-service job is assigned to exactly one qualified
  caregiver.
- Caregiver routes form an ordered path from the caregiver's terminal point
  through assigned jobs, optional lunch, selected restock nodes, and the return
  terminal point.
- Route timing respects travel times, service durations, caregiver shifts, lunch
  timing, and infection-control buffers after contact-precaution visits.
- Patient time windows determine tardiness.
- Source UHHC synchronization semantics are enforced for simultaneous and
  sequential two-service patients.
- Local handoff rows enforce selected service order, spacing, and caregiver
  relation requirements.
- Territory and high-acuity guardrails are enforced per caregiver.
- Single-unit portable equipment kits cannot be used by overlapping jobs or
  restock events, and caregiver changes require the listed handoff time.
- After a listed kit is used at a trigger infection-status patient, any later
  same-caregiver reuse of that kit requires a selected restock node at the
  configured terminal and duration.
- Caregiver recovery history prevents high-acuity or contact-precaution jobs
  from starting before the caregiver's recovery-ready time.
- Overtime, idle time, missed lunch, preferences, optional skips, and tardiness
  contribute to the score.

The reference solver uses `SCIP relative gap = 0.0005` (0.05%) by default.

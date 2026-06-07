# Agent Brief: Home Healthcare Routing and Scheduling

You are helping a home healthcare provider build a one-day visit plan from a
UHHC instance. Read the local problem statement and data files as the source of
truth. The important work is to understand the care operations well enough to
produce a high-quality, checkable route plan.

# Problem Statement
## Situation

The provider assigns caregivers to patient visits across one day. A patient may
need one or two services. Each service has its own clinical skill requirement
and duration. Caregivers start and end at their terminal point, have limited
working shifts, and can only perform services for which they are qualified.

The source UHHC instance also includes time-window metadata, optional patients,
caregiver preferences, lunch-break expectations, travel times, and score
weights. Additional local policy tables describe territory coverage,
high-acuity workload, infection-control spacing, portable equipment kits,
selected clinical handoff rules, contact-precaution kit restocking, and
rolling recovery eligibility from prior-day workload. Treat these policy tables
as part of the planning request, not as after-the-fact commentary.

## Business Goal

Create a daily plan that covers required care, chooses worthwhile optional
care, respects caregiver capabilities and operating policies, and keeps travel,
delay, idle time, overtime, missed breaks, preference misses, and skipped
optional patients low.

The data includes score weights. A value marked `HARD` means the provider treats
that issue as unacceptable. Numeric weights indicate tradeoffs that the provider
is willing to make when care quality, travel, and staffing pressure conflict.

## Care Visit Rules

Every non-optional patient should receive all requested services. Optional
patients may be skipped, but if an optional patient is accepted, all of that
patient's requested services should be planned.

Each service must be performed by a caregiver who has the matching ability.
Patient time windows are listed in `data/instance.json`; the instance metadata
states whether the window is judged at service start or service end. The travel
time matrix is also in `data/instance.json`.

Some patients require two services. The source instance may describe whether
those services are independent, simultaneous, or sequential. Additional
handoff expectations for selected patients are listed in
`data/handoff_rules.csv`.

Caregivers start from their listed terminal point and return to their listed
terminal point. A caregiver with a lunch expectation may take one lunch event
during the route. A lunch event uses service `lunch_break`; it may be recorded
at a patient home already on the route or at a terminal point.

## Local Provider Policies

### Territory and Acuity

The provider tries to keep caregivers mostly inside their normal territory. A
limited number of out-of-territory visits is allowed, because real staffing
days are messy. High-acuity patients also create extra documentation and
handoff load, so each caregiver has a daily high-acuity guardrail.

### Infection Control

Some patients require contact precautions. When a caregiver leaves a contact
precaution visit and later sees a standard-care patient, the route should leave
enough time for cleanup before the next service begins. This cleanup time is
listed by service in `data/service_requirements.csv`.

### Portable Equipment

Some services require shared portable kits. The provider owns only the number
of kits listed in `data/equipment_kits.csv`. When a kit moves between
caregivers, leave the listed handoff time between uses.

Some reusable kits have a stricter rule after contact-precaution care. If a
caregiver uses one of the kits listed in `data/kit_restock_rules.csv` at a
patient whose infection status matches the trigger in that table, that same
caregiver may not use that kit again later in the route until recording an
explicit restock event at the listed terminal point for the listed number of
minutes.

### Clinical Handoffs

The care team added a few patient-specific handoff notes. These notes are in
`data/handoff_rules.csv` and should be read as clinical protocol requirements,
not as preferences.

### Rolling Recovery Eligibility

The provider also considers prior-day workload before assigning sensitive care.
Rows in `data/caregiver_history.csv` state when a caregiver becomes eligible
for high-acuity or contact-precaution visits. Routine standard-care visits may
still be scheduled before that recovery-ready time when the caregiver's shift
allows it.

## Data Dictionary

`data/instance.json`

- `metadata`: scoring metadata, timing mode, horizon, and source name.
- `distances`: travel-time matrix between terminal points and patients.
- `terminal_points`: caregiver start/end locations.
- `caregivers`: caregiver ids, abilities, terminal points, shifts, and lunch
  expectations.
- `patients`: patient ids, requested services, durations, time windows,
  optional status, preferences, and source synchronization metadata.
- `services`: service ids and default durations.
- `lunch_breaks`: lunch timing window and minimum lunch length.

`data/caregiver_profiles.csv`

- `caregiver_id`: caregiver id from the instance.
- `territory`: normal service territory.
- `max_out_of_territory_patients`: daily out-of-territory allowance.
- `max_high_acuity_patients`: daily high-acuity allowance.
- `profile_note`: operational explanation.

`data/patient_attributes.csv`

- `patient_id`: patient id from the instance.
- `territory`: patient territory.
- `acuity`: routine or high-acuity care.
- `infection_status`: standard care or contact precaution.
- `attribute_note`: operational explanation.

`data/service_requirements.csv`

- `service_id`: service id from the instance.
- `kit_id`: portable kit needed for the service, or blank if none.
- `cleanup_after_contact`: cleanup time after a contact-precaution visit with
  this service.
- `require_same_location_lunch_allowed`: whether a lunch event may be taken at
  the patient home after this service.
- `service_note`: operational explanation.

`data/equipment_kits.csv`

- `kit_id`: portable equipment identifier.
- `available_units`: number of interchangeable kits.
- `handoff_minutes`: time needed when the kit changes caregivers.
- `kit_note`: operational explanation.

`data/handoff_rules.csv`

- `patient_id`: patient id.
- `first_service_id`, `second_service_id`: services involved in the note.
- `sequence_note`: plain-language care note.
- `min_gap_minutes`, `max_gap_minutes`: acceptable handoff spacing.
- `caregiver_relation`: whether the two services should use the same or
  different caregivers.

`data/kit_restock_rules.csv`

- `kit_id`: portable kit subject to depot restock after selected uses.
- `trigger_infection_status`: patient infection status that triggers the
  restock rule for that kit.
- `restock_location`: terminal point where the kit can be restocked.
- `restock_minutes`: time consumed by the restock event.
- `policy_note`: operational explanation.

`data/caregiver_history.csv`

- `caregiver_id`: caregiver id from the instance.
- `prior_day_status`: prior workload category used by the provider.
- `recovery_ready_minute`: earliest time for the listed sensitive-care class.
- `applies_to`: visit class affected by the recovery rule.
- `history_note`: operational explanation.

## Required Output

Create `submissions/solution.json` with this shape:

```json
{
  "routes": [
    {
      "caregiver_id": "c1",
      "locations": [
        {
          "patient": "p0",
          "service": "s3",
          "arrival_time": 234,
          "departure_time": 279
        }
      ]
    }
  ]
}
```

For service visits, `arrival_time` is the service start time and
`departure_time` is the service end time. For lunch, set `service` to
`lunch_break`; `patient` may be a patient id already on the route or a terminal
point id.

For kit restock events, set `patient` to the required terminal point and set
`service` to `kit_restock:<kit_id>`, such as `kit_restock:lift_assist`. The
arrival and departure times should cover the full restock duration.

The final `solution.json` must be checkable without depending on solver state.

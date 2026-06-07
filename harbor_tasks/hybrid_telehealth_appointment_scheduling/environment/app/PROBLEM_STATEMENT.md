# Agent Brief: Hybrid Telehealth Appointment Scheduling

You are helping an ambulatory clinic place in-person and telehealth appointments into a three-day schedule. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit the required files under `/app/submissions`.

# Hybrid Telehealth Appointment Scheduling

A clinic is blending in-person visits and telehealth appointments across several specialties. Each patient has a required specialty, appointment type, timing window, priority, and possible mode restrictions. Some patients have a preferred clinician because of continuity of care, and a small number require that clinician.

The clinic wants a feasible schedule that respects provider availability, specialty matching, room and virtual-channel capacity, exam-room needs, and provider daily workload limits. Among feasible schedules, it prefers shorter waits from each patient's earliest slot, continuity with preferred providers, and mode choices that fit operational preferences.

## Data

- `config.json`: objective weights and feasibility tolerance.
- `providers.csv`: provider specialties, daily slot limits, and mode capabilities.
- `slots.csv`: ordered appointment slots, day labels, and room/channel capacities.
- `appointment_types.csv`: appointment category attributes, including whether an exam room is needed and whether telehealth is allowed.
- `patients.csv`: requested specialty, appointment type, timing window, priority, allowed modes, and continuity information.
- `provider_availability.csv`: provider-slot availability.

## Rules

Every patient must be scheduled exactly once. The assigned provider must have the right specialty, be available in the chosen slot, and support the chosen mode. The patient and appointment type must also allow the chosen mode. Each provider can see at most one patient in a slot and cannot exceed the daily slot limit. In-person visits consume room capacity, telehealth visits consume virtual-channel capacity, and exam-room appointments consume exam-room capacity. Assignments must lie within each patient's timing window; continuity-required patients must use their listed provider.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`patient_id,provider_id,slot_id,mode`

`mode` must be either `in_person` or `telehealth`.

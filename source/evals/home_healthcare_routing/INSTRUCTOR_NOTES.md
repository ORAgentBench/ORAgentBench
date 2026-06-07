# Instructor Notes

## Source Choice

This environment uses `instances/validation/i-116.json` from the public UHHC
repository. The instance is small enough for iterative modeling but includes a
useful mix of features:

- 4 caregivers and 10 patients,
- caregiver skills and working shifts,
- mandatory and optional patients,
- one independent two-service patient,
- one sequential optional two-service patient,
- lunch expectations,
- caregiver preferences,
- weighted travel, tardiness, idle, overtime, optional-patient, and lunch costs.

The public task adds local provider policy tables to increase
natural-language-to-modeling difficulty without giving agents a math-ready
formulation:

- territory and high-acuity guardrails,
- contact-precaution cleanup buffers,
- single-unit portable equipment kits,
- patient-specific clinical handoff notes,
- explicit depot restock before same-caregiver reuse of selected kits after
  contact-precaution care,
- recovery-ready timing for high-acuity or contact-precaution assignments after
  prior-day workload.

## Hidden Evaluation

The public agent environment contains no evaluator. Use:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/home_healthcare_routing/scripts/evaluate_solution.py --solution submissions/solution.json --env-dir .
```

The evaluator checks observable solution properties:

- required patients are completed,
- optional patients are either skipped or fully completed,
- submitted services exist and are not duplicated,
- caregiver skill eligibility,
- source time-window, route-time, and synchronization semantics,
- lunch-event validity and missed lunches,
- patient-specific handoff rules,
- territory and high-acuity guardrails,
- infection-control cleanup spacing,
- shared equipment-kit availability and handoff timing,
- contact-triggered kit restock event location, duration, and reuse ordering,
- caregiver recovery-ready eligibility for high-acuity and contact-precaution
  visits,
- weighted score components reconstructed from the submitted route plan.

## Reference Solver

`scripts/solve_reference.py` builds a compact SCIP reference model and defaults
to `SCIP relative gap = 0.0005`. After adding the kit restock and recovery rules, the
solver found a feasible reference solution with evaluator score `16077.0` in a
30-second sanity run:

- served patients: `p0`, `p1`, `p2`, `p3`, `p5`, `p7`, `p8`,
- skipped optional patients: `p4`, `p6`, `p9`,
- served service count: `9`,
- total travel: `442.0`,
- total tardiness: `196.0`,
- highest tardiness: `147.0`,
- max idle time: `176.0`,
- total waiting time: `0.0`,
- missed lunch breaks: `1.0`.

The generated route includes an explicit `kit_restock:lift_assist` event at
`d0` after `c4` serves contact-precaution patient `p1` and before the same
caregiver reuses the lift-assist kit.

The hidden evaluator should be treated as the scoring authority. The reference
solver is included for calibration and regression checks.

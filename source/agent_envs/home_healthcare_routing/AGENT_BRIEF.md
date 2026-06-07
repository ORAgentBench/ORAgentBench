# Agent Brief: Home Healthcare Routing and Scheduling

You are helping a home healthcare provider build a one-day visit plan from a
UHHC instance. Read the local problem statement and data files as the source of
truth. The important work is to understand the care operations well enough to
produce a high-quality, checkable route plan.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure-Python heuristic, published solution lookup, or a
non-SCIP/PySCIPOpt solver. Set the SCIP relative gap to `0.0005` (0.05%).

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

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/instance.json`
- `data/caregiver_profiles.csv`
- `data/patient_attributes.csv`
- `data/service_requirements.csv`
- `data/equipment_kits.csv`
- `data/handoff_rules.csv`
- `data/kit_restock_rules.csv`
- `data/caregiver_history.csv`
- `submissions/solution_template.json`

## Deliverables

Create the submission artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the care
  scheduling request and scoring priorities.
- `solution.json`: the caregiver routes.
- `solve_log.md`: what you ran, the resulting score, and any relevant solver
  or feasibility notes.

The `solution.json` file must follow the route format shown in
`submissions/solution_template.json`. Include one route object per caregiver
you use. Omitted caregivers are treated as unused.

Before finishing, run the provided evaluator on your `solution.json` and include
the main score and feasibility result in `solve_log.md`.

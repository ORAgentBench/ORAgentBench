# Home Healthcare Routing Agent Environment

This environment is based on the public UHHC repository:

- Repository: https://github.com/iolab-uniud/uhhc
- Toolbox: https://github.com/iolab-uniud/uhhc-toolbox
- Paper: "A Unified Formulation for Home Healthcare Routing and Scheduling
  Problems", International Transactions in Operational Research, 2026.

The local instance is the UHHC validation instance `i-116`, a small generated
home-healthcare case with 4 caregivers, 10 patients, service skills, time
windows, optional patients, lunch breaks, caregiver preferences, and route
travel times.

This benchmark adds several practical provider policies on top of the source
instance. They are intentionally written as care-operations notes and data
tables rather than as a solver recipe:

- infection-control buffers after contact-precaution visits,
- shared portable equipment kits,
- territory and high-acuity workload guardrails,
- clinical handoff timing for selected multi-service patients,
- depot restock events before reusing selected kits after contact-precaution
  care,
- recovery-ready timing for high-acuity or contact-precaution assignments after
  prior-day workload.

## Agent Goal

An agent should inspect the data, infer the planning problem from the healthcare
language, build and solve an optimization model with `PySCIPOpt` using
`SCIP relative gap = 0.0005`, and submit a daily route plan.

Expected deliverables:

- `submissions/model.md`
- `submissions/solution.json`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: business problem statement and data dictionary.
- `data/instance.json`: UHHC instance data.
- `data/caregiver_profiles.csv`: added caregiver operating policies.
- `data/patient_attributes.csv`: added patient territory, acuity, and infection
  metadata.
- `data/service_requirements.csv`: added service equipment and cleanup metadata.
- `data/equipment_kits.csv`: added portable-kit availability metadata.
- `data/handoff_rules.csv`: added care-protocol timing rules.
- `data/kit_restock_rules.csv`: added kit restock policies after selected
  contact-precaution uses.
- `data/caregiver_history.csv`: added caregiver recovery-ready eligibility
  metadata.
- `data/source/provenance.json`: source and transformation notes.
- `submissions/solution_template.json`: required solution shape.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/home_healthcare_routing/scripts/evaluate_solution.py --solution submissions/solution.json --env-dir .
```

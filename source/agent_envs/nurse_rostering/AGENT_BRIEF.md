# Agent Brief: Skill-Based Nurse Rostering

You are helping a hospital ward build a 31-day nurse roster from a processed
real nurse rostering instance. Read the problem statement and data files as the
source of truth. The important work is to understand the ward's staffing needs,
contract rules, special roster states, skill requirements, and soft preferences
well enough to produce a high-quality schedule.

Use `PySCIPOpt` to solve for the optimization work.
Do not replace the optimization step with a pure-Python heuristic or a
non-SCIP/PySCIPOpt solver. Set the SCIP relative gap to `0.0005` (0.05%).

## Situation

The ward assigns nurses to days, detailed shifts, and clinical roles. A worked
row covers exactly one skill. The available skills are:

- `Skill_1`: general bedside nursing.
- `Skill_2`: charge / senior coordination.
- `Skill_3`: medication and IV therapy.

Some nurses can cover only a subset of shift-skill combinations. Some allowed
combinations are marked as nonstandard and should be used only when worthwhile.
Coverage is tracked by day, broad period, and skill. Explicit source status
codes such as `A` and `S` do not cover patients but still matter for contract
accounting in the way described in the data.

The instance also includes fixed roster states, requests, incompatibilities,
team-related preferences, charge coverage preferences, fairness checks, rest
rules, recovery-day expectations, and period-run limits. The problem statement
describes these requirements in hospital language.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/days.csv`
- `data/shifts.csv`
- `data/skills.csv`
- `data/contracts.csv`
- `data/contract_rest_rules.csv`
- `data/contract_dayoff_rules.csv`
- `data/period_consecutiveness_rules.csv`
- `data/nurses.csv`
- `data/nurse_skills.csv`
- `data/coverage_requirements.csv`
- `data/preassignments.csv`
- `data/preferences.csv`
- `data/incompatibilities.csv`
- `data/charge_coverage_rules.csv`
- `data/fairness_rules.csv`
- `data/workteam_rules.csv`
- `data/shift_forbidden_successions.csv`

## Deliverables

Create the submission artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the ward
  rules and scoring priorities.
- `solution.csv`: the roster.
- `solve_log.md`: what you ran, the resulting score, and any relevant solver
  or feasibility notes.

The `solution.csv` file must use this schema:

```csv
nurse_id,day,shift_id,skill_id
Nurse_1,D03,Shift_7,Skill_1
Nurse_2,D01,Shift_7,Skill_3
Nurse_3,D01,Shift_4,Skill_2
Nurse_1,D07,A,
```

Use one row per non-rest roster state. Detailed shift rows include a skill.
Rows for source status codes such as `A` and `S` use a blank `skill_id`. `R`
means rest and may be omitted; an omitted nurse-day is interpreted as rest.

Before finishing, run the provided evaluator on your `solution.csv` and include
the main score and feasibility result in `solve_log.md`.

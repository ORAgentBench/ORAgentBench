# Reference Model: Processed Real Nurse Rostering

The hidden reference solver uses a compact MILP.

## Sets

- `N`: nurses.
- `D`: days.
- `S`: shifts.
- `K`: three modeled skills: general, charge, and medication/IV coverage.
- `A`: eligible `(nurse, shift, skill)` combinations from `nurse_skills.csv`.
- `Q`: explicit non-rest status codes such as `A` and `S`.
- `C`: coverage rows `(day, period, skill)`.
- `L`: contract rest rules from `contract_rest_rules.csv`.
- `G`: recovery-day rules from `contract_dayoff_rules.csv`.
- `P`: period consecutiveness rules.
- `H`: charge-coverage rules.
- `F`: fairness rules.

## Variables

- `x[n,d,s,k]` binary: nurse `n` works shift `s` with skill `k` on day `d`.
- `q[n,d,c]` binary: nurse `n` receives non-coverage status code `c` on day `d`.
- `insufficient[c]`, `understaff[c]`, `exceeding[c]` continuous staffing slack
  variables.
- Extra binary/continuous slack variables for soft incompatibilities and
  workteam, charge-coverage, and fairness rules.

## Objective

Minimize the exact penalty reconstructed by the evaluator:

- minimum staffing shortfall,
- optimal staffing shortfall,
- staffing above optimal,
- nonstandard shift-skill assignments,
- soft preassignments and preferences,
- soft incompatibilities,
- workteam shortfalls,
- charge-coverage shortfalls,
- fairness excess-spread penalties.

## Main Constraints

- At most one detailed shift or explicit status over all eligible roster states
  for each nurse and day.
- Each detailed shift assignment covers exactly one skill; advanced-skill
  assignments do not automatically satisfy general coverage.
- Coverage slacks and hard maximums for every period-skill coverage row,
  including the augmented Early targets for `Skill_2` and `Skill_3`.
- Contract min/max assignments and working minutes, using detailed shifts plus
  `A`/`S` on contract working weekdays and the source `average_work_minutes`
  convention.
- Sliding-window constraints for maximum consecutive worked and off days.
- Consecutive-day rest and forbidden succession constraints.
- Long-rest constraints after configured consecutive counted-assignment
  streaks.
- Recovery-day constraints after configured consecutive counted-assignment
  streaks.
- Period run-length constraints for `Day`, `Early`, and `Late` assignments.
- Night-spacing constraints.
- Sunday, holiday, weekend-count, and complete-weekend constraints.
- Hard preassignments and hard incompatibilities.
- Conditional charge-coverage constraints: when a controlled period is staffed,
  require or penalize missing nurses from the listed pool assigned to the
  required charge skill.
- Fairness constraints: bound or penalize max-min spread for each listed nurse
  group and metric.

The reference solver uses `SCIP relative gap = 0.0005` (0.05%) by default.

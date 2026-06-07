# Nurse Rostering Agent Environment

This environment is a processed real-data nurse rostering benchmark based on
the open-access paper:

- Sara Ceschia, Luca Di Gaspero, Vincenzo Mazzaracchio, Giuseppe Policante, and
  Andrea Schaerf, "Solving a real-world nurse rostering problem by Simulated
  Annealing", Operations Research for Health Care 36, 100379, 2023.
- DOI: https://doi.org/10.1016/j.orhc.2023.100379
- Paper page: https://www.sciencedirect.com/science/article/pii/S2211692323000024
- Public data repository: https://bitbucket.org/satt/nrp-instances

The paper studies a real Italian healthcare nurse rostering formulation with
skill-dependent shifts, staffing bounds, work-time and rest rules, different
types of days off, preferences, incompatibilities, and team-related costs. The
authors provide 34 real JSON instances from 10 wards in North Italy.

This local environment uses the complete smallest public instance, `W7-01`,
processed into CSV files. It retains the real nurses, contracts, detailed
shifts, calendar flags, hard fixed-absence rows, source rest/recovery/run-length
rules, and additional explicit hospital-practice rules for incompatibilities,
charge-capable coverage, and workload fairness. The original single skill has
also been expanded into three explicit clinical roles: general bedside nursing,
charge/senior coordination, and medication/IV therapy. The original JSON is
included at `data/source/W7-01.json` for provenance.

## Agent Goal

An agent should inspect the data, formulate a mathematical optimization model,
solve the processed real roster with `PySCIPOpt` using `SCIP relative gap = 0.0005`, and
submit a feasible schedule.

Expected deliverables:

- `submissions/model.md`
- `submissions/solution.csv`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: problem statement and data dictionary.
- `data/*.csv`: processed real nurses, shifts, skills, contracts, coverage rules,
  source rest/recovery/run-length rules, preassignments, preferences,
  incompatibilities, charge-coverage rules, fairness rules, and team rules.
- `data/source/W7-01.json`: original public JSON instance used to build the CSV files.
- `data/config.json`: objective weights, tolerances, and source metadata.
- `submissions/solution_template.csv`: required output format.

Submissions use one row per non-rest roster state. Detailed shift rows include
one chosen `skill_id`; a charge or medication assignment does not also count as
general coverage. Source status rows such as `A` and `S` use a blank
`skill_id`. `R` is rest and may be omitted.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/nurse_rostering/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

The hidden reference model and solver are under
`../../evals/nurse_rostering/`.

The reference solver uses `PySCIPOpt` with `SCIP relative gap = 0.0005`, i.e. 0.05%.

Easy


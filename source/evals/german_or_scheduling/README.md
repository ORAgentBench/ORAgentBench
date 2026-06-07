# German OR Weekly Surgery Scheduling

This environment turns a recent real-world operating-room planning data source
into a medium-size weekly surgery scheduling benchmark. It is inspired by the
German operating-room benchmarking initiative described in Health Care
Management Science and by the companion public Zenodo data set:

- Article DOI: https://doi.org/10.1007/s10729-024-09672-9
- Public data DOI: https://doi.org/10.5281/zenodo.7147921

The task is designed to test natural-language-to-optimization modeling. The
public statement describes hospital operations in coordinator language; hidden
evaluation recomputes feasibility and schedule quality from the submitted CSV.

## Instance Scale

- 66 elective or time-sensitive cases
- 5 planning days
- 4 operating rooms
- 8 surgical teams
- shared equipment pools, shared anesthesia pods, PACU capacity bands,
  protected access windows, paired cases, and contamination sequencing

The data is deliberately moderate in size. The hard part should be recognizing
and formulating the operational logic, not pushing a large solver instance.

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: business problem statement and data schema.
- `data/config.json`: source citation, time units, and policy parameters.
- `data/cases.csv`: cases that need weekly scheduling decisions.
- `data/case_types.csv`: OPS/patient-type duration and requirement summaries.
- `data/process_steps.csv`: how process-time components map to resources.
- `data/days.csv`: planning-day metadata.
- `data/rooms.csv`: room capabilities and anesthesia-pod assignments.
- `data/room_calendar.csv`: room open, regular end, and latest exit times.
- `data/teams.csv`: surgical team service scopes.
- `data/team_availability.csv`: team daily availability and case limits.
- `data/equipment.csv`: shared equipment pools.
- `data/pacu_capacity.csv`: PACU bed capacity by day and time band.
- `data/protected_windows.csv`: high-priority room access reservations.
- `data/source/provenance.json`: source and transformation assumptions.
- `submissions/solution_template.csv`: required solution shape.

Expected agent deliverables are `submissions/model.md`,
`submissions/solve.py`, `submissions/solution.csv`, and
`submissions/solve_log.md`.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/german_or_scheduling/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

## Data Synthesis and Anonymization

The public German source provides procedure classes, case-mix counts, and
perioperative process-time summaries, not a directly usable weekly roster for a
named hospital. This benchmark therefore keeps the source's clinical structure
and planning-time summaries, then synthesizes a one-week specialized general
surgery instance with anonymized case, team, room, and equipment identifiers.

No patient identifiers, staff names, hospital names, or real weekly assignment
records are included. Calendar limits, protected windows, paired-case notes,
PACU bands, and team availability are realistic operating policies added to
make the natural-language modeling task evaluable.

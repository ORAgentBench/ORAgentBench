# Agent Brief: German OR Weekly Surgery Scheduling

You are helping the operating-room management office of a specialized-care
German hospital prepare next week's general-surgery program.

This benchmark evaluates whether you can translate realistic scheduling notes
into an optimization model. The source data is intentionally presented as
hospital planning information rather than as a solver recipe. Read the problem
statement and the CSV files carefully before deciding what needs to be modeled.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure heuristic, a greedy dispatcher, or a solver-free
script. Set SCIP's relative gap target to `0.0005`; if the run stops on a
time limit, submit the best feasible plan and document the status.

## Situation

The hospital has a one-week list of elective and time-sensitive cases. The case
mix and process-time summaries come from a public German operating-room
benchmarking data set. Each case has an OPS procedure code, patient type,
surgical team, clinical timing notes, and procedure characteristics. Rooms have
different opening hours, equipment, infection-control suitability, and shared
anesthesia coverage.

The OR office wants a plan that can actually be run: patients should be placed
on suitable days and rooms, teams and shared equipment should not be overbooked,
PACU pressure should remain manageable, and the week should preserve protected
capacity for high-priority work.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/days.csv`
- `data/cases.csv`
- `data/case_types.csv`
- `data/process_steps.csv`
- `data/rooms.csv`
- `data/room_calendar.csv`
- `data/teams.csv`
- `data/team_availability.csv`
- `data/equipment.csv`
- `data/pacu_capacity.csv`
- `data/protected_windows.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the OR
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the schedule.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
case_id,status,day,room_id,planned_start_minute
```

Use `status = scheduled` for cases placed on the weekly program. Use
`status = postponed` only when the planning notes make postponement acceptable.
For postponed cases, leave `day`, `room_id`, and `planned_start_minute` blank.

`planned_start_minute` is minutes after midnight on the submitted day.

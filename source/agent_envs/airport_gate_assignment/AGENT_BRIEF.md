# Agent Brief: Integrated Airport Gate Assignment

You are helping the airport operations control center assign tomorrow's
turnaround flights to contact gates or remote apron stands.

This benchmark evaluates whether you can translate realistic airport planning
notes into an optimization model. The public data is intentionally presented as
an operations packet rather than as a solver recipe. Read the problem statement
and CSV files carefully before deciding what needs to be modeled.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure heuristic gate dispatcher, or solver-free
script. Set SCIP's relative gap target to `0.0005`; if the run stops on a
time limit, submit the best feasible plan and document the status.

## Situation

The airport has a compact one-day schedule with narrow-body and wide-body
flights, two terminals, contact gates, taxiway metering groups by departure
bank, several remote apron positions, passenger
connection flows, and declared landside capacities. Gate choices affect both
airside feasibility and passenger flows through security, immigration, and bus
transfer facilities. Several flights are also linked by same-aircraft rotations,
some wide-body stands are flexible MARS pairs, and each gate or apron operation
uses a limited ground-handler team.

The airport wants a plan that can actually be run: compatible gates, no
overlapping gate occupancy, no blocked adjacent or MARS stands, no broken
same-gate aircraft rotations, limited remote apron usage, handler workloads
within their bank capacities, taxiway metering limits within departure banks,
landside capacities within declared limits, and reasonable walking connections
for critical transfer passengers.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/flights.csv`
- `data/gates.csv`
- `data/facility_capacity.csv`
- `data/adjacent_gate_conflicts.csv`
- `data/mars_gate_groups.csv`
- `data/aircraft_rotations.csv`
- `data/gate_turnaround_buffers.csv`
- `data/remote_bank_limits.csv`
- `data/handler_capacity.csv`
- `data/taxiway_metering.csv`
- `data/connections.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the airport
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the assignment.
- `solution.csv`: the submitted gate plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
flight_id,assignment_type,gate_id
```

Use `assignment_type = gate` when a flight is assigned to a contact gate and
provide the `gate_id`. Use `assignment_type = apron` when a flight is assigned
to a remote apron stand and leave `gate_id` blank.

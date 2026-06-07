# Agent Brief: Electric Bus Depot Charging

You are helping a transit agency prepare the overnight and midday charging plan
for a small battery-electric bus depot.

This benchmark evaluates whether you can translate an operations packet into an
optimization model. The public data is intentionally written as planning
instructions and CSV tables rather than as a solver recipe. Read all files
before deciding how to model the charge schedule.

Use `PySCIPOpt` to solve. Do not replace the
optimization step with a pure heuristic charger dispatcher, or
solver-free script. Set SCIP's relative gap target to `0.0005`; if the run
stops on a time limit, submit the best feasible plan and document the status.

## Situation

The depot must assign scheduled service blocks to qualified buses and keep the
resulting bus duties charged while sharing six chargers, two electrical
feeders, a site import limit, and a small plug-in crew. Chargers have different
plug types, minimum stable power levels, outage windows, and aisle constraints.
Some hours are covered by a utility demand-response event. Each bus also has a
state-of-charge charging curve and a limit on the number of plug-in sessions to
avoid excessive driver moves and battery-wear events.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/buses.csv`
- `data/service_blocks.csv`
- `data/chargers.csv`
- `data/plug_compatibility.csv`
- `data/charging_curve.csv`
- `data/feeder_capacity.csv`
- `data/site_import_limits.csv`
- `data/aisle_capacity.csv`
- `data/crew_capacity.csv`
- `data/price_profile.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of how you interpreted the depot
  planning notes and how your optimization approach handles them.
- `solve.py`: the script used to create the charge schedule.
- `solution.csv`: the submitted charging plan.
- `solve_log.md`: commands run, solver status, solution summary, and
  verification notes.

The `solution.csv` file must have exactly these columns:

```csv
row_type,bus_id,block_id,hour,charger_id,power_kw
```

Use one `assignment` row for every service block and one `charge` row for each
bus-hour in which the bus is plugged in and charging. Omit bus-hours with zero
charging power.

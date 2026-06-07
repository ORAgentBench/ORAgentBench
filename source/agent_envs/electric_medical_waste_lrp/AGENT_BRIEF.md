# Agent Brief: Electric Medical Waste Location-Routing

You are helping a regional healthcare logistics team plan one day of infectious
medical-waste collection with electric vehicles. The public data gives clinics,
EVs, treatment facilities, charging stations, and a directed urban travel-energy
matrix. The plan must collect every clinic's red-bag and yellow-bag waste,
respect clinic service windows, unload at compatible treatment facilities, keep
hazardous waste from riding too long, and manage EV battery state with partial
charging when needed.

This is a hard benchmark. A plain monolithic routing model can struggle within
the five-minute solve budget because the instance combines treatment-facility
selection, multi-compartment vehicle capacity, time windows, load-dependent EV
energy, partial recharge amounts, curfew-sensitive loaded road movements, and
onboard infection-risk exposure. Build a feasible plan first. Then improve it
with a fast exact model, decomposition, route-first/cluster-second repair,
large-neighborhood search, local search, warm starts, or a matheuristic if that
is more reliable than waiting for a full branch-and-bound solve.

Use `PySCIPOpt` if you build a MIP. Set SCIP's relative gap target to `0.0005`
when you use an exact or hybrid model. If a solve hits the time limit, submit
the best feasible route plan you have and document the checks in
`submissions/solve_log.md`.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/nodes.csv`
- `data/clinics.csv`
- `data/vehicles.csv`
- `data/vehicle_waste_permits.csv`
- `data/treatment_facilities.csv`
- `data/facility_waste_rules.csv`
- `data/facility_receiving_windows.csv`
- `data/incompatible_pickup_pairs.csv`
- `data/chargers.csv`
- `data/travel_energy_arcs.csv`

The hidden evaluator is not available in the public agent environment. Rebuild
your own feasibility checks from the public data and record them in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: your interpretation of the planning problem and the method you used.
- `solve.py`: a script that creates the submitted route plan from the public data.
- `solution.csv`: the route-event table described below.
- `solve_log.md`: commands run, solver or heuristic status, objective estimate,
  and feasibility checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,vehicle_id,sequence,node_id,clinic_id,facility_id,charger_id,charge_kwh
```

Each used vehicle must have ordered event rows. Use `start` at its start depot,
`pickup` for clinic visits, `unload` for treatment facility visits, `charge` for
charging-station visits, and `end` at its end depot. Unused vehicles should have
no rows.

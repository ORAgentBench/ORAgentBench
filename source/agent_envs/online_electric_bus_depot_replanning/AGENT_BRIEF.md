# Online Electric Bus Depot Replanning

You are the control desk for a battery-electric bus depot running a full service day under online updates. At the current step, use only the trip, grid, charger, and event data visible in `/app`.

Work only inside `/app`. Do not use the internet or hidden verifier files.

## Current Required Artifacts

For the initial planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Later steps will request `model_step2.md`, `solve_step2.py`, `step2_replan.csv`, `solve_log_step2.md`, then `model_step3.md`, `solve_step3.py`, `step3_replan.csv`, and `solve_log_step3.md`.

Every plan CSV must use this exact header:

```csv
row_type,item_id,bus_id,trip_id,charger_id,start_min,end_min,energy_kwh,decision
```

Use `trip` rows for every visible service trip. A trip row has `decision=operate` or `decision=cancel`; operated trips must name a bus, canceled trips leave `bus_id` blank. Use optional `charge` rows to describe depot charging sessions; each charge row needs a unique `item_id`, bus, charger, start minute, end minute, and delivered kWh.

## Planning Expectations

Build a feasible plan quickly, then improve operating cost if time remains. This is a medium-sized online energy-and-vehicle scheduling problem, not a toy assignment. A plain monolithic time-indexed MIP may struggle under a five-minute solve attempt because vehicle-trip sequencing, battery state recursion, discrete charger occupancy, feeder caps, demand-response periods, charger outages, incident crew limits, bus derating notices, reserve requirements, and frozen replanning commitments interact.

Good approaches may use rolling-horizon repair, block-based construction, SOC-feasible insertion heuristics, charger-feeder local search, a restricted MIP over congested windows, or a hybrid exact-plus-heuristic method. Feasibility comes first; the verifier then scores canceled service, energy cost, carbon cost, battery-stress charging, and replanning changes.

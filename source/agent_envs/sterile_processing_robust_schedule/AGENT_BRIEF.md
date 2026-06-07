# Agent Brief: Sterile Processing Robust Schedule

You are advising a hospital perioperative command center that must publish a
single operating-room schedule and a scenario-ready sterile-processing plan for
the next surgical day. The bottleneck is not only room time: reusable instrument
trays must cycle through decontamination, washer capacity, skilled assembly,
sterilization, drying, inspection, vendor check-in, and occasional emergency
sterilization.

This benchmark evaluates whether you can turn a realistic hospital packet into
a defensible optimization model or a carefully validated hybrid method. A plain
all-in-one MIP can struggle inside the five-minute benchmark solve budget
because the plan combines first-stage case scheduling, scenario-specific tray
recourse, batch processing on shared equipment, specialty skills, implant
quarantine, loaner-tray arrivals, robotic assembly eligibility, constrained
case-cart delivery through sterile elevators, and costly emergency cycles.
Build a feasible schedule first, then improve it with a fast MIP, rolling
horizon, decomposition, dispatching heuristic, local repair, large-neighborhood
search, or another documented matheuristic when that is more reliable under the
time limit.

Use `PySCIPOpt` if you build an exact or matheuristic model. Set SCIP's
relative gap target to `0.0005` when you use a MIP. If your solve hits a time
limit, submit the best feasible schedule you have and explain the checks you
ran in `submissions/solve_log.md`.

## Situation

The hospital wants to complete as many clinically important cases as possible
while limiting late starts, room overtime, sterile-processing overtime, loaner
tray cost, and emergency sterilization risk. The OR start times are a common
plan for the day. The sterile-processing department may then adapt the tray
wash, assembly, sterilization, loaner, and emergency-cycle plan to each
operating scenario.

The public data is written as operational tables rather than as a solver-ready
formulation. Read every data file before modeling, and make your own validation
checks before submitting.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/cases.csv`
- `data/rooms.csv`
- `data/tray_types.csv`
- `data/case_tray_requirements.csv`
- `data/washers.csv`
- `data/sterilizers.csv`
- `data/assembly_stations.csv`
- `data/scenarios.csv`
- `data/loaner_vendors.csv`
- `data/specialty_rules.csv`
- `data/cart_delivery_routes.csv`
- `data/cart_delivery_windows.csv`

The hidden evaluator is not mounted inside this public agent environment.
Build your own feasibility checks from the data files and record those checks
in `submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: your interpretation of the planning problem and the optimization
  or heuristic method you used.
- `solve.py`: the script used to create the submitted schedule.
- `solution.csv`: the case schedule, scenario tray sourcing, and scenario
  reprocessing batches, and cart delivery departures.
- `solve_log.md`: commands run, method status, objective or score if available,
  and feasibility checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,case_id,room_id,start_min,scheduled,tray_type,quantity,source,source_case_id,batch_id,washer_id,wash_start,assembly_station,assembly_start,sterilizer_id,sterilizer_start,loaner_vendor,emergency_flag,notes
```

Use one `case` row for every surgical case. Case rows leave `scenario_id`,
tray, batch, equipment, and vendor fields blank. Set `scheduled` to `1` or `0`;
scheduled cases must include a room and start time.

For every scenario and scheduled case, use `tray` rows to state how the needed
instrument trays are supplied. The source must be `initial`, `reprocessed`,
`loaner`, or `emergency`; loaner rows must name a vendor.

Use `batch` rows for reprocessed tray batches. Batch rows belong to one
scenario, name a tray type and quantity, identify the dirty source case or
`INIT`, and provide washer, assembly station, and sterilizer timing.

Use one `cart` row for every scheduled case in every scenario. In a `cart`
row, put the cart route in `source`, the cart id in `batch_id`, the departure
minute in `start_min`, the scheduled room in `room_id`, and the total number of
tray sets on that cart in `quantity`. The cart departure is the time by which
the trays must actually be sterile or checked in; do not wait until incision
time to count tray availability.

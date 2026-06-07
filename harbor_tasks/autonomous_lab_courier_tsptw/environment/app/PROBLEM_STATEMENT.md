# Autonomous Lab Courier TSPTW

A hospital campus is using one autonomous courier to visit laboratory, clinic, and pharmacy stops during a short operating wave. The courier starts at the hub, must visit every non-depot stop exactly once, respect each stop's service time window, and return to the hub before the deadline.

The planning goal is to minimize total travel cost while producing an auditable route schedule. Waiting is allowed when the courier arrives before a stop opens, but the recorded service arrival and departure times must be consistent with travel times, service times, and the listed windows.

You are helping a hospital campus schedule one autonomous courier route with stop time windows. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit all required files under `/app/submissions`. Use PySCIPOpt for the optimization step. The final CSV should list the visit order and service timing for every non-depot stop.


## Data

- `config.json`: depot, start time, return deadline, and feasibility tolerance.
- `stops.csv`: stop type, time window, and service duration. The depot row is included for reference and should not appear as a customer visit in the submission.
- `travel_times.csv`: directed travel time and travel cost between every pair of stops.

## Rules

The route starts at the depot at the listed start time. Visit each non-depot stop exactly once. Consecutive submitted visits must allow enough directed travel time from the previous stop and enough service time before departure. Arrival times must fall inside the stop's time window. After the last stop, the courier must have enough time to return to the depot by the return deadline.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`route_order,stop_id,arrival_min,departure_min`

Use route orders `1, 2, ...` with one row for each non-depot stop. Do not include the depot row.

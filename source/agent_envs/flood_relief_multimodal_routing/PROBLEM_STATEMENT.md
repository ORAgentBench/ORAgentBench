# Flood Relief Multimodal Routing
You are planning last-mile relief deliveries after a flood. Read
`PROBLEM_STATEMENT.md` and every file under `data/`, then build an optimization
model and solver that produces:

- `submissions/model.md`
- `submissions/solve.py`
- `submissions/solve_log.md`
- `submissions/solution.csv`

A municipal response team must deliver relief kits from a depot to shelters
after severe flooding. The road truck can move between staging points using the
surviving road network. At any staging point it visits, the team may unload dry
shelters directly, launch the drone for one-shelter trips, and launch the
inflatable boat for multi-shelter trips from suitable ramps.

The goal is to complete the operation quickly while prioritizing urgent
shelters. The score combines the route completion time with weighted delay
penalties for shelters served after their response deadlines. Riskier drone
landings and slower flooded-water boat segments also affect the realized
response time.

Hard operational rules:

- The truck starts and ends at the depot.
- Every shelter must be served exactly once.
- Dry shelters may be served directly by the truck only from their listed dry
  staging point.
- Flooded shelters cannot be served directly by truck.
- Drone deliveries must use a listed feasible launch option and must fit within
  the drone payload and endurance limits.
- Boat deliveries must launch from a visited ramp, follow the submitted order
  within each boat trip, serve only flooded shelters, and respect boat capacity
  and trip-duration limits.
- Drone and boat activities at a staging point must finish before the truck
  leaves that point.
- Staging points with poor launch clearance cannot launch drone trips.
- Staging points without a boat ramp cannot launch boat trips.

Data dictionary:

- `config.json`: fleet capacities, service-time parameters, and scoring
  weights.
- `staging_points.csv`: depot and candidate truck stops.
- `road_edges.csv`: surviving road links between staging points.
- `shelters.csv`: shelter demand, response priority, direct truck staging point,
  and deadline.
- `drone_options.csv`: feasible drone launch choices and flight-time/risk data.
- `boat_travel.csv`: water travel times between boat ramps and flooded shelters,
  and between flooded shelters.
- `priority_weights.csv`: lateness multipliers by shelter priority.
- `weather_windows.csv`: launch reliability notes by operating period.
- `access_notes.csv`: noisy field notes that may explain why some options are
  awkward even when they are technically available.

Submission schema:

Write `submissions/solution.csv` with exactly these columns:

```csv
row_type,sequence,node_id,trip_id,mode,shelter_id,launch_node
```

Rows of type `truck_stop` define the truck route. Use increasing integer
`sequence` values. The first and last truck stop must be `D0`.

Rows of type `delivery` define shelter service. For `mode=truck`, provide the
served `shelter_id` and the visited staging point in `node_id`. For
`mode=drone`, provide a `trip_id`, the `shelter_id`, and `launch_node`. For
`mode=boat`, provide a `trip_id`, `sequence` within that boat trip, the
`shelter_id`, and `launch_node`.
Drone and boat rows may leave `node_id` blank; if `node_id` is populated, it
must match `launch_node`.

# CBD Same-Day Delivery Routing
You are an optimization agent helping Global Logistics plan same-day CBD
deliveries.

Global Logistics is planning one day of deliveries into a congested central
business district. The depot dispatches a small mixed fleet to serve office
towers, clinics, hotels, retail sites, and an annex location. Each customer
must be visited exactly once, the truck must start and finish at the depot, and
service can begin only during an accepted receiving appointment.

The planning team wants the least total driving distance while respecting the
operational rules published in the data files.

## Public Data

- `config.json` gives the depot location, depot operating day, tolerances, and
  travel-time convention.
- `vehicles.csv` lists the available trucks, capacities, shifts, and maximum
  route durations.
- `vehicle_distance_limits.csv` gives the maximum route distance each vehicle
  may drive on this CBD duty because of battery reserve, permit, or fuel
  planning rules.
- `vehicle_stop_limits.csv` gives the maximum number of staffed customer stops
  a vehicle type may handle on one route under CBD curb and dwell permits.
- `traffic_periods.csv` lists the time bands used for traffic controls.
- `traffic_time_rules.csv` lists time-dependent travel multipliers and any
  zone-to-zone movements that are closed during a traffic period.
- `driver_break_rules.csv` gives the continuous-duty threshold and the required
  waiting break for long routes.
- `customers.csv` lists customer coordinates, demand, service duration,
  return-pickup quantity, building, zone, dock, and handling class.
- `appointment_options.csv` lists the appointment windows a customer will
  accept. Some customers have a backup appointment.
- `dock_capacity.csv` limits how many service starts may be booked into each
  dock capacity group.
- `vehicle_zone_access.csv` states which vehicle types are allowed in each CBD
  zone.
- `escort_rules.csv` lists same-vehicle security escort rules and required
  service order for selected building pairs.
- `route_pair_conflicts.csv` lists customer pairs that cannot ride on the same
  route because of handling or security policies.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
vehicle_id,stop_sequence,customer_id,appointment_id,arrival_time,service_start_time,departure_time
TRK1,1,C02,C02_PRIMARY,823.0,825.0,915.0
```

Do not include depot rows. Every customer must appear exactly once.

## Feasibility Rules

- Every customer must appear exactly once.
- A vehicle route starts at the depot, visits its listed customers in stop
  sequence order, and returns to the depot by the vehicle shift end.
- Arrival times must use the traffic period active when the vehicle leaves the
  previous stop or depot. If a matching traffic rule gives a multiplier, apply
  it to the normal travel time. If a matching rule marks the movement closed,
  that direct movement cannot be used at that departure time.
- A vehicle leaves the depot carrying all deliveries assigned to its route.
  At each stop it unloads that customer's delivery units and picks up the
  listed return units. The onboard load must stay within vehicle capacity
  throughout the route.
- Each vehicle's total route distance cannot exceed its published duty limit.
- Each vehicle route must respect the maximum customer-stop count for its
  vehicle type.
- Any route whose depot-to-depot duty exceeds the break rule's minimum route
  duration must include a qualifying waiting break before the continuous-duty
  threshold is reached. A customer wait can count when it is at least the
  required break length.
- Each selected appointment must belong to the served customer, and service
  must begin inside that appointment window.
- The service departure time must equal the service start time plus the
  customer's service duration.
- A vehicle must be allowed to enter every zone on its route.
- Dock capacity groups cannot exceed their published service-start counts.
- Same-vehicle escort pairs must be handled by the same vehicle, with the
  first customer served before the second and within the published start-gap
  limit.
- Route conflict pairs cannot appear on the same vehicle route.
- The objective is total travel distance from the depot through every route and
  back to the depot.

# Agent Brief: Fuel Tanker Compartment Routing

You are planning one day of liquid-fuel replenishment for a regional terminal. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build a model or a strong hybrid method, and submit all required files under `/app/submissions`.

Required files:
- `/app/submissions/model.md`
- `/app/submissions/solve.py`
- `/app/submissions/solve_log.md`
- `/app/submissions/solution.json`

# Fuel Tanker Compartment Routing

A fuel distributor must replenish petrol stations from one terminal during a single operating day. The dispatcher must decide which tanker performs each trip, when the tanker is loaded at the terminal rack, which stations the trip visits, how the ordered fuel items are assigned to physical tank compartments, and how much of each order is delivered.

The goal is to minimize the total operating cost, including trip activation costs, travel cost, hazardous-route surcharge, preferred-window lateness, and any allowed short-fill penalty. Every station order must be served within its allowed delivery window, and the submitted plan must be operationally executable by the listed fleet and loading rack.

## Data

All input files are in `/app/data/`.

- `config.json`: depot id, time units, shift limits, loading duration, rack capacity, and driver-rest parameters.
- `products.csv`: fuel products, density, and hose-contamination family.
- `vehicles.csv`: tanker availability, vehicle class, trip limits, working-time limits, fixed trip cost, distance cost, and permitted station classes.
- `compartments.csv`: physical tanker compartments, capacities, product compatibility, and the compartment group used for unloading precedence.
- `stations.csv`: station locations, access class, delivery windows, service times, split permission, and risk zone.
- `orders.csv`: requested fuel items by station and product, minimum acceptable delivery, and short-fill penalty.
- `loading_slots.csv`: available terminal rack start times and rack capacity.
- `loading_bays.csv`: bay-specific hose-family compatibility, vehicle-class limits, and bay use cost.
- `terminal_cleaning_rules.csv`: minimum cleanout time and cost when a bay switches between hose-contamination families.
- `rest_stops.csv`: approved driver break locations.
- `risk_zones.csv`: travel-time and hazardous-surcharge factors by origin/destination risk zone pair.
- `road_adjustments.csv`: local travel-time overrides for a few difficult approaches.
- `station_product_rules.csv`: station-specific rules for products that must arrive together.
- `vehicle_station_exceptions.csv`: access exceptions for individual vehicle/station pairs.

Times are minutes after midnight. Distances are inferred from coordinates with the risk-zone and local-road adjustments. The depot is `DEPOT`.

## Operational Rules

Each order item must be delivered once. The delivered quantity may be slightly below the requested amount only if it remains at or above the listed minimum acceptable amount; any shortfall is penalized. Orders for a station that is not marked as split-permitted must all be delivered on the same tanker trip and at the same station visit.

Each trip starts at the depot, is loaded in one terminal loading bay and one listed loading slot, visits one or more customer stations, may visit an approved rest stop, and returns to the depot. Loading slots have limited parallel rack capacity, and the same bay cannot load more than one tanker at a time. A bay can only load compatible hose families and vehicle classes. When consecutive trips assigned to the same bay require different hose-contamination families, the next load may start only after the required cleanout interval. A tanker cannot start a new trip until its previous trip has returned and completed the listed turnaround time.

Vehicles are heterogeneous. A vehicle can only visit stations whose access class is permitted for that vehicle, unless a vehicle-station exception explicitly allows or blocks the visit. Trip volume, payload weight, number of trips per vehicle, and vehicle working-time limits must all be respected.

Fuel must be assigned to physical compartments. A compartment can carry at most one delivered order item on a trip, cannot exceed its volume capacity, and must be compatible with the product. The industry unloading practice used here is middle compartments before rear compartments before front compartments: for a trip, any rear compartment delivery must occur no earlier than all middle-compartment deliveries on that trip, and any front-compartment delivery must occur no earlier than all middle and rear deliveries.

Station arrivals must fall within the station delivery windows. Arriving after a station's preferred latest time but before its hard latest time is allowed with a penalty. Service time includes a fixed station setup plus product-specific unloading time. If continuous on-duty time between the departure from depot or a qualifying rest stop and a later departure exceeds the configured driver threshold, insert a rest stop with the required break duration.

Some stations have product pairing rules. If a row in `station_product_rules.csv` marks a product pair as `same_trip_required`, both products must arrive in the same trip when both are ordered by that station.

## Submission Schema

Write `/app/submissions/solution.json` with this structure:

```json
{
  "trips": [
    {
      "vehicle_id": "T01",
      "trip_id": "T01_1",
      "bay_id": "BAY_A",
      "load_start_min": 360,
      "stops": [
        {"node_id": "S01", "arrival_min": 430.5, "departure_min": 452.0}
      ],
      "deliveries": [
        {
          "order_id": "O001",
          "stop_sequence": 1,
          "compartment_id": "C3",
          "quantity_liters": 4200.0
        }
      ]
    }
  ]
}
```

`stops` should not include the depot. Stop sequence numbers are 1-based in the order listed. Rest stops use their rest-stop node id and have no deliveries. Every delivery must refer to a stop sequence whose node is the order's station. Every trip must include a listed `bay_id`.

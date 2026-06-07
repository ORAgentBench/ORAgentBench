# Agent Brief: Green Hydrogen Hub Resilience Planning

You are helping a regional clean-energy authority prepare a one-day operating
and resilience plan for a network of green hydrogen production hubs. The
network serves transit depots, critical backup-power customers, port drayage,
an industrial pilot, and airport ground equipment. Renewable power, demand,
water permits, module derates, and road capacity all vary across the supplied
stress scenarios.

# Green Hydrogen Hub Resilience Planning

## Planning Goal

Prepare a risk-aware plan for a regional green hydrogen hub over a 12-hour
operating day. The authority must decide a common infrastructure posture before
knowing which stress scenario occurs. After the scenario is realized, the plan
may adapt hourly production, renewable and grid energy use, storage, and tube
trailer deliveries.

The goal is to minimize daily infrastructure cost plus expected operating cost
and a tail-risk surcharge for expensive scenarios. Operating costs include
electrolyzer operation, grid energy, water, module starts, high-purity
polishing, trailer trips, emissions, venting, and unmet hydrogen demand.

## Operational Rules

Infrastructure decisions are shared across all scenarios. A site can operate
only within its selected electrolyzer-module count, tank-module count, and
polishing decision. Tank modules increase usable storage above the listed base
storage. High-purity customers can be served only by hydrogen that was polished
at a site with polishing capability.

Every scenario policy must account for each hour of production-site operation.
Online modules are integer counts. If modules are online, production must be at
least the site's minimum-load fraction and no more than the scenario-adjusted
module capacity. Module starts are limited over the day. Production consumes
energy and water. Renewable energy is limited by the scenario-adjusted
forecast; grid energy is limited by the scenario site-hour cap and counts
toward the scenario emissions cap.

Hydrogen storage is stateful at every site. Ending inventory equals prior
inventory plus production minus outbound deliveries and venting. Inventories
must stay within the selected storage capacity, and final inventory must meet
the site requirement. The whole network must also maintain a system reserve at
the end of every hour.

Deliveries move along listed site-customer lanes. Each lane has a tube-trailer
payload, trip cost, driver-hours requirement, normal hourly trip cap, and
hazmat delivery window. Scenario-hour rows may close or tighten a lane. A
delivery row cannot exceed the trip capacity implied by its submitted trip
count, and scenario-hour driver hours cannot exceed the scenario cap.

Every customer-hour demand must be either delivered or listed as shortfall.
Scenario-level service floors apply by customer. Critical customers have much
tighter hourly shortfall caps, so delaying them across several hours is risky
even if total daily service looks acceptable.

This task is designed for a short solve budget. A strong approach may combine
an infrastructure master problem, scenario subproblems, warm-started MIPs, and
repair heuristics for truck trips and inventories rather than relying on one
large cold-start model.

## Data Dictionary

`data/config.json`

- global conversion factors, reserve target, risk settings, penalties, and
  numerical tolerance.

`data/sites.csv`

- production sites, electrolyzer module limits, minimum load, variable costs,
  tank options, initial/final inventories, water permits, startup limits, and
  polishing costs.

`data/customers.csv`

- customer segments, purity requirement, service floor, hourly shortfall cap,
  and shortage penalty.

`data/lanes.csv`

- eligible tube-trailer lanes from production sites to customers, payloads,
  hourly trip caps, driver hours, trip cost, and hazmat delivery windows.

`data/scenarios.csv`

- scenario probability, narrative label, grid-price multiplier, emissions cap,
  and driver-hour budget.

`data/hourly_forecast.csv`

- site-hour renewable availability, grid price, and grid emissions intensity
  before scenario multipliers.

`data/base_customer_hourly_demand.csv`

- baseline customer demand profile used to interpret scenario demand shifts.

`data/scenario_site_hourly.csv`

- scenario-hour renewable, module-capacity, water-permit, and grid-capacity
  multipliers for each production site.

`data/scenario_customer_hourly_demand.csv`

- realized customer-hour hydrogen demand in each scenario.

`data/scenario_lane_hourly.csv`

- scenario-hour lane trip caps, travel multipliers, and closure flags.

## Submission Format

Create `submissions/solution.json`. The top-level `solution.json` object must contain:

```json
{
  "infrastructure": [],
  "operations": [],
  "deliveries": [],
  "shortfalls": []
}
```

Use one `infrastructure` row for every production site. Use one `operations`
row for every scenario, hour, and site. Use one `shortfalls` row for every
scenario, hour, and customer. `deliveries` may be sparse, but every delivery
row must reference a known lane and include both delivered kilograms and truck
trip count.

`infrastructure` rows:

```json
{
  "site_id": "PORT_SOLAR",
  "active": true,
  "electrolyzer_modules": 4,
  "tank_modules": 3,
  "polishing_active": true
}
```

`operations` rows:

```json
{
  "scenario_id": "BASE",
  "hour": 0,
  "site_id": "PORT_SOLAR",
  "online_modules": 1,
  "startup_modules": 1,
  "production_kg": 30.0,
  "renewable_mwh": 22.0,
  "grid_mwh": 0.0,
  "storage_end_kg": 20.0,
  "vent_kg": 0.0,
  "water_m3": 3.45,
  "polishing_kg": 20.0
}
```

`deliveries` rows:

```json
{
  "scenario_id": "BASE",
  "hour": 0,
  "lane_id": "PORT_SOLAR__PORT_DRAYAGE",
  "kg": 21.0,
  "trips": 1
}
```

`shortfalls` rows:

```json
{
  "scenario_id": "BASE",
  "hour": 1,
  "customer_id": "BUS_DEPOT",
  "kg": 1.0
}
```

Use nonnegative numeric values. Hours are `0` through `11`. Integer fields must
be submitted as whole numbers.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language mathematical model or algorithm description.
- `solve.py`: the script used to create the submitted policy.
- `solution.json`: the infrastructure and scenario policy.
- `solve_log.md`: commands run, solver status, objective or score if known, and
  validation notes.


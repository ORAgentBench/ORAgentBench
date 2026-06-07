# Metro Cell Tower Coverage Expansion

A regional telecom provider is extending cellular coverage across residential neighborhoods, clinics, schools, transit nodes, industrial blocks, and a harbor edge. The planning team has a fixed deployment budget and a set of candidate tower locations. Each tower has build cost, annual operating burden, throughput capacity, fiber readiness, backup power status, radio channel, backhaul group, equipment type, and a limit on how many demand areas it can serve. Each demand area has population, enterprise-device demand, service priority, and a minimum acceptable radio signal score.

Choose which candidate towers to build and which demand areas to serve from those towers. A served area must be assigned through one listed feasible coverage link, and each served area can be assigned to at most one tower. The plan should maximize service value net of operating and backhaul burden while satisfying budget, tower, district, backhaul, resiliency, diversity, and interference rules.

## Planning Rules

- Tower build decisions are binary. A tower is either activated or not.
- Service assignment decisions are binary. A demand area is either served by a specific listed tower-area link or it is not served by that link.
- A demand area may only be served through a link listed in `coverage_links.csv`.
- A served link must use an active tower, and its signal score must meet the demand area's minimum signal requirement.
- Each served area may be assigned to no more than one tower.
- Tower build cost must stay within the deployment budget in `config.json`.
- Each active tower consumes annual operating burden in the score, has a throughput capacity, and has a maximum number of demand-area assignments.
- The plan must activate at least the configured number of fiber-ready towers and backup-power towers.
- Critical demand areas have stricter service rules: served critical areas must respect the critical latency limit, and when required by `config.json`, must be served from towers that have both fiber readiness and backup power.
- The total population covered in critical demand areas must meet the global critical-coverage floor.
- Each district must meet its population coverage share, enterprise-device service floor, and minimum number of covered critical areas.
- Each tower type must respect its minimum and maximum active-tower counts.
- Each backhaul group has a throughput capacity, maximum number of active towers, required number of fiber-ready active towers, and lease burden when used.
- District radio-channel diversity rules require enough active channels and resilient channels. When a district requires an alternate channel for critical service, a critical area cannot rely only on the same resilient radio channel as its serving tower.
- Interference-pair rules limit which nearby or conflicting towers may be built together.
- Service value is based on covered population, enterprise devices, critical-facility service, radio signal quality, and latency. The objective subtracts active-tower operating burden and active backhaul lease burden according to the weights in `config.json`.

## Data

- `config.json`: deployment budget, global resiliency requirements, scoring weights, critical-service thresholds, and feasibility tolerance.
- `candidate_towers.csv`: tower location, type, district, build cost, operating cost, capacity, fiber readiness, backup power, radio channel, backhaul group, assignment limit, and coverage radius context.
- `demand_areas.csv`: demand area location, district, class, population, enterprise devices, critical flag, minimum signal score, value weights, and service tier.
- `coverage_links.csv`: feasible tower-area radio links with signal score, demand load, and expected latency.
- `backhaul_groups.csv`: shared backhaul capacity, active-tower limit, fiber-ready requirement, and lease cost.
- `district_requirements.csv`: district-level population, enterprise-device, and critical-area service floors.
- `tower_type_rules.csv`: minimum and maximum active towers by equipment type.
- `interference_pairs.csv`: tower pairs with co-build limits.
- `district_channel_diversity.csv`: district-level radio-channel diversity and resilient-channel requirements.

## Submission

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
row_type,tower_id,area_id,value
```

Use `build` rows to activate towers. A build row must leave `area_id` blank and use value `1`. Use `serve` rows to assign one demand area to one activated tower through a feasible coverage link, also with value `1`. Omit zero-valued rows.

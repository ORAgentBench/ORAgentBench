# Metro Cell Tower Coverage Expansion

A regional telecom provider is extending cellular coverage across residential
neighborhoods, clinics, schools, transit nodes, industrial blocks, and a harbor
edge. The planning team has a fixed deployment budget and a list of candidate
tower locations. Each tower has a build cost, operating burden, capacity,
backhaul group, equipment type, and reliability attributes. Each demand area has
population, enterprise-device demand, service priority, and radio-quality
requirements.

Choose which towers to build and which demand areas to serve. A demand area may
only be served through a listed feasible radio link, and a served area consumes
throughput on its assigned tower and backhaul group. The plan must satisfy
district service floors, critical-facility coverage rules, tower-type mix
policy, district radio-channel diversity, resilient-channel availability, and interference spacing restrictions while maximizing service value net
of operating burden.

## Data

- `config.json`: budget, global resiliency requirements, scoring weights, and
  tolerances.
- `candidate_towers.csv`: tower attributes, including type, location, cost,
  capacity, fiber readiness, backup power, radio channel, backhaul group, and
  assignment limits.
- `demand_areas.csv`: area attributes, including district, demand class,
  population, enterprise devices, critical flag, minimum signal score, and value
  weights.
- `coverage_links.csv`: feasible tower-area radio links with signal score,
  demand load, and expected latency.
- `backhaul_groups.csv`: shared backhaul limits, lease costs, and resiliency
  requirements.
- `district_requirements.csv`: district-level minimum covered population share,
  enterprise-device service floor, and critical-area floor.
- `tower_type_rules.csv`: minimum and maximum active towers by equipment type.
- `interference_pairs.csv`: tower pairs that cannot both be active.
- `district_channel_diversity.csv`: district radio-channel diversity and resilient-channel requirements.

## Submission Schema

Write `/app/submissions/solution.csv` with columns
`row_type,tower_id,area_id,value`.

Use `build` rows to mark activated towers with value `1`. Use `serve` rows to
assign a demand area to a tower with value `1`.

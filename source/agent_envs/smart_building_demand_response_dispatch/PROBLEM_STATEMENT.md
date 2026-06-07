# Smart Building Demand Response Dispatch

A campus building operator is responding to a grid flexibility event. Each zone can shed some load during event periods, but occupied zones accumulate comfort impact and must rebound some of the shed energy later. Rebound must follow earlier shed rather than being scheduled in advance. The plan should minimize shed discomfort, rebound energy cost, and unmet grid-request penalties while respecting critical load, shed/rebound limits, zone comfort budgets, and rebound balance.

## Data

- `zones.csv`: zone type, thermal mass, comfort budget, rebound factor, and shed penalty.
- `periods.csv`: event periods, requested kW reduction, energy price, and outdoor temperature.
- `zone_period_load.csv`: zone-period baseline load, critical minimum, max shed, max rebound, and occupancy flag.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,zone_id,period,value`. Use `shed`, `rebound`, and `unmet_request` rows.

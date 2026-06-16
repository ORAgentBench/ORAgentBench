# Agent Brief: Cold-Chain Locker Capacity Planning

You are helping a grocery and pharmacy operator configure shared pickup lockers with ambient, chilled, and frozen modules. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit all required files under `/app/submissions`.

# Cold-Chain Locker Capacity Planning

A grocery and pharmacy operator is deciding how to configure shared pickup lockers. Demand zones include ambient, chilled, and frozen orders. Each candidate locker can be opened and fitted with a limited number of temperature-specific modules, subject to staff and energy limits.

## Data

- `config.json`: penalty and tolerance settings.
- `lockers.csv`: candidate lockers, opening costs, staff hours, and energy limits.
- `demand_zones.csv`: order demand, temperature requirement, and service target.
- `locker_modules.csv`: module capacity, maximum module count, cost, and energy use by locker and temperature zone.
- `zone_locker_arcs.csv`: feasible zone-locker assignments and travel costs.

## Rules

A locker must be opened before it can receive modules or serve demand. Orders can only be assigned along feasible arcs. Each demand zone must meet its service target. Ambient, chilled, and frozen orders consume only matching module capacity. Module counts are integer and limited by locker-temperature rules. Locker staff hours and energy use cannot be exceeded.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,locker_id,zone_id,temperature_zone,value`

Use `row_type=open` for locker openings, `module` for module counts, `assignment` for orders assigned from a zone to a locker, and `unmet` for unmet orders. Leave unused identifiers blank as appropriate.
For `assignment` rows, fill `locker_id` and `zone_id`; `temperature_zone` may be blank or may repeat the zone's required temperature. For `unmet` rows, fill `zone_id`; `locker_id` must be blank and `temperature_zone` may be blank or may repeat the zone's required temperature.

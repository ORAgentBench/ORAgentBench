# Agent Brief: Industrial Water Reuse Blending

You are helping an industrial park allocate reclaimed water sources to process users. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit all required files under `/app/submissions`.

# Industrial Water Reuse Blending

An industrial park wants to reuse treated process water from several sources. Each process user has a demand and water-quality limits for dissolved solids, nitrogen, and hardness. A user can receive a blend from multiple feasible sources, but the blended quality must stay within that user's limits.

## Data

- `config.json`: shortfall penalty and tolerance settings.
- `reuse_sources.csv`: source availability, unit cost, and quality concentrations.
- `water_users.csv`: process demand, minimum service rate, and maximum quality concentrations.
- `source_user_lanes.csv`: feasible source-user transfer lanes, lane capacities, and transfer costs.

## Rules

Water can flow only on feasible lanes. Each source has limited available volume. Each user may have a small shortfall, but must meet its minimum service rate. For each served user, the volume-weighted blended concentration for every listed quality attribute must not exceed the user's limit.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,source_id,user_id,value`

Use `row_type=flow` for reused-water flow from a source to a user and `row_type=shortfall` for unmet demand by user. Leave the unused source field blank for shortfall rows.

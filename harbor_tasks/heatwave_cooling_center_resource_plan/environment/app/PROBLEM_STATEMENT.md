# Agent Brief: Heatwave Cooling Center Resource Plan

You are helping a city emergency-management office choose cooling centers and allocate scarce heatwave-response resources. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit the required files under `/app/submissions`.

# Heatwave Cooling Center Resource Plan

A city is preparing for a three-day extreme heat alert. It can open a subset of candidate cooling centers, assign vulnerable residents from each neighborhood to feasible centers, and place limited resources such as staff teams, water pallets, cooling buses, and medical kits.

The city wants to cover enough residents in every neighborhood, especially higher-risk neighborhoods, while controlling center opening cost, resource cost, travel burden, and the penalty for residents left unserved. Capacity comes from both the physical center and the resources placed there, so opening a center without enough support resources is not useful.

## Data

- `config.json`: unserved penalty and feasibility tolerance.
- `centers.csv`: candidate centers, districts, opening costs, base capacity, and accessibility rating.
- `neighborhoods.csv`: district, heat-vulnerable population, high-risk share, and minimum service rate.
- `coverage.csv`: feasible neighborhood-center pairs and travel-based assignment cost.
- `resources.csv`: resource budgets, unit costs, people supported per unit, and minimum units required when a center opens.
- `center_resource_limits.csv`: center-specific maximum placements by resource.

## Rules

Residents can only be assigned along feasible coverage pairs. A center can serve residents only if it is open. Every neighborhood must meet its minimum service rate, but serving more is allowed up to the listed vulnerable population. Assigned residents at a center may not exceed the center's base capacity plus the temporary overflow capacity supplied by cooling buses. Resource placements must stay within citywide supply, center-specific limits, and minimum support levels for each open center. Staff teams and water pallets must each provide enough support capacity for all assigned residents at a center; medical kits must cover at least the high-risk portion of assigned residents. Backup generators are treated as required resilience support for any opened center.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,neighborhood_id,center_id,resource_id,value`

Use `row_type=open` for center-opening rows, `row_type=assignment` for assigned resident counts, and `row_type=resource` for resource placements. Leave unused identifier columns blank as appropriate.

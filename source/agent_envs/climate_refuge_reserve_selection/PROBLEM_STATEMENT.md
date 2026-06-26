# Climate Refuge Reserve Selection

A coastal conservation agency is planning a portfolio of wetland parcels for climate adaptation. Each selected parcel receives one action: protection, restoration, or migration easement. The portfolio must be chosen before the agency knows how severe sea-level stress, salinity shift, restoration success, and development pressure will be in the planning year.

The goal is to maximize expected conservation value plus a reward for a strong worst-scenario conservation floor, net of capital and maintenance burden.

You are helping a coastal conservation agency choose a one-year portfolio of wetland and upland-migration parcels. The agency can protect, restore, or secure migration easements on selected parcels before knowing which sea-level, salinity, restoration-success, and development-pressure scenario will occur.

## Data

- `parcels.csv`: candidate parcels with region, owner type, area, marsh and upland-migration indices, acquisition cost, maintenance cost, staff effort, salinity resilience, corridor flag, public-access flag, and action eligibility.
- `actions.csv`: action-specific cost, maintenance, staff, habitat, upland, and nursery multipliers.
- `features.csv`: conservation features such as taxa or ecosystem-service targets, their home region, value, vulnerability weight, base target, and priority minimum-rate requirement.
- `scenarios.csv`: climate and land-use scenarios with probabilities and stress multipliers.
- `parcel_feature_habitat.csv`: sparse parcel-to-feature habitat contribution links with base habitat units and connectivity factors.
- `parcel_conflicts.csv`: parcel pairs that cannot both be selected because of negotiation-window or access-road conflicts.
- `region_requirements.csv`: minimum and maximum selected parcels, public-access requirements, and staff-day caps by implementation region.
- `config.json`: global budgets, corridor requirement, selected-parcel bounds, robust-floor weight, and scoring settings.

## Operating Rules

Each selected parcel must use exactly one eligible action. Unselected parcels should not appear in the final plan.

The portfolio must respect the capital budget, annual maintenance budget, total staff-day budget, restoration nursery-unit budget, minimum and maximum selected-parcel counts, and minimum number of selected migration-corridor parcels.

The agency also has implementation-balance rules: the portfolio must include at least the configured number of permanent protection actions and migration-easement actions, while restoration actions cannot exceed the configured maximum. These rules reflect legal permanence, future marsh migration needs, and limited contractor capacity for restoration work.

Each region has a minimum and maximum number of selected parcels, a minimum number of selected public-access parcels, and a staff-day cap. Parcel pairs listed in `parcel_conflicts.csv` cannot both be selected.

For each scenario, selected parcel-action pairs contribute habitat units to conservation features using the parcel-feature link, the action multipliers, parcel salinity resilience, and scenario stress multipliers. A feature is counted as covered in a scenario only when its accumulated habitat units reach the scenario-adjusted target.

Features carrying a priority coverage obligation are evaluated together in every scenario: the conservation value of the covered priority features must reach the required share of total priority-feature value. The plan also receives a robust-floor reward based on the weakest scenario's covered conservation value.

## Submission Schema

Write `submissions/solution.csv` with exactly these columns:

```csv
parcel_id,action
```

Include one row for each selected parcel. `action` must be one of `protect`, `restore`, or `migration_easement`, and it must be allowed for that parcel. Do not include duplicate parcel rows.

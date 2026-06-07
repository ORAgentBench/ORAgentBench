# Coastal Aquaculture Feed and Oxygen Planning

A near-shore aquaculture operator is planning one week of feed delivery and emergency aeration. Cages differ by species, biomass, daily ration bands, protein needs, and oxygen thresholds. Feed formulas differ in protein, fishmeal share, cost, digestibility, and oxygen load. Weather and water conditions change by day, limiting barge feed capacity, fishmeal allowance, and aerator hours.

Choose feed quantities by cage, day, and feed formula, plus aeration hours by cage and day. The plan should minimize feed and aeration cost while meeting cage ration bands, protein needs, dissolved-oxygen safeguards, daily feed-barge capacity, site aerator capacity, and daily fishmeal limits.

## Data

- `cages.csv`: cage species, biomass, ration bounds, protein requirement, and oxygen threshold.
- `feed_options.csv`: formula nutrition, fishmeal share, cost, oxygen load, and digestibility.
- `days.csv`: water conditions and daily operating limits.
- `cage_day_conditions.csv`: cage-day appetite and oxygen-sensitivity adjustments.
- `config.json`: aeration oxygen response and feasibility tolerances.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,cage_id,day,feed_id,value`.

Use `feed` rows for kilograms of a feed formula. Use `aeration` rows with blank `feed_id` for aerator hours. Omit zero-valued rows.

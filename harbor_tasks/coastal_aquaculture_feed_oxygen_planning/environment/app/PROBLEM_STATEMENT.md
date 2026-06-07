# Coastal Aquaculture Feed and Oxygen Planning

A near-shore aquaculture operator is planning one week of feed delivery and emergency aeration. Cages differ by species, biomass, daily ration bands, protein needs, and dissolved-oxygen safeguards. Feed formulas differ in protein content, fishmeal share, cost, digestibility context, and oxygen load. Weather and water conditions change by day, affecting baseline oxygen, appetite, fishmeal allowance, feed-barge capacity, power cost, and available aerator hours.

Choose feed quantities by cage, day, and feed formula, plus aeration hours by cage and day. Feed and aeration quantities are continuous operational amounts. The plan should minimize feed and aeration cost while keeping every cage within safe feeding and oxygen ranges and respecting sitewide daily operating limits.

## Planning Rules

- For each cage and day, total feed must stay within the cage's minimum and maximum ration band after applying that cage-day appetite factor.
- The blended protein delivered to each cage-day must meet the cage's minimum protein fraction.
- Dissolved oxygen for each cage-day starts from the day's baseline oxygen, increases with aeration hours, and is reduced by cage biomass sensitivity and the oxygen load of the selected feeds.
- Each cage-day must meet the cage's minimum dissolved-oxygen threshold.
- Daily total feed across all cages and formulas must not exceed the feed-barge capacity.
- Daily total aeration hours across all cages must not exceed the aerator-hour limit.
- Daily fishmeal use across all cages and formulas must not exceed the fishmeal limit.
- Feed cost is charged per kilogram of each formula. Aeration cost includes the fixed aeration cost per hour plus the day's power cost contribution.

## Data

- `cages.csv`: cage species, biomass, base minimum and maximum feed quantities, minimum protein fraction, and minimum dissolved-oxygen threshold.
- `feed_options.csv`: feed formula name, protein fraction, fishmeal share, cost per kilogram, oxygen load per kilogram, and digestibility context.
- `days.csv`: daily water conditions, baseline oxygen, feed-barge capacity, aerator-hour limit, power cost, and fishmeal limit.
- `cage_day_conditions.csv`: cage-day appetite factors and oxygen-sensitivity adjustments.
- `config.json`: aeration oxygen gain, fixed aeration cost, and numerical feasibility tolerance.

## Submission

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
row_type,cage_id,day,feed_id,value
```

Use `feed` rows for kilograms of a feed formula assigned to a cage on a day. Use `aeration` rows for aerator hours assigned to a cage on a day; aeration rows must leave `feed_id` blank. Values must be nonnegative, and zero-valued rows may be omitted.

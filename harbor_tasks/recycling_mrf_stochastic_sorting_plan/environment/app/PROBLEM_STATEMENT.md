# Recycling MRF Stochastic Sorting Plan

A regional materials recovery facility must commit to a one-shift operating plan before the true quality of inbound recycling loads is known. The facility can open sorting lines, assign labor hours, and schedule quality-control tests before the shift. After each possible scenario is realized, it decides how many tons from each inbound batch to process on each eligible line and how many tons of each clean commodity to sell into buyer contracts.

You are planning one operating shift for a regional materials recovery facility (MRF). The facility receives municipal recycling batches from several collection zones. The same pre-shift staffing and line-opening plan must work across several possible realizations of inbound volume, material mix, labor drag, and buyer demand.

The planning goal is to maximize expected operating margin while protecting the facility against poor-quality storm-week collections and buyer shortfalls.


## Data

- `sorting_lines.csv`: sorting line capacities, technology family, accepted material streams, staffing limits, fixed and variable operating costs, and quality-control limits.
- `line_commodity_recovery.csv`: commodity recovery efficiency by line.
- `inbound_batches.csv`: inbound municipal batches, stream type, wet/high-contamination flags, available baseline tons, and any minimum processing commitment for priority municipal loads.
- `commodities.csv`: buyer commodity prices, contract floors, sales caps, and shortfall penalties.
- `scenarios.csv`: probabilities and scenario multipliers for inbound volume, demand, labor drag, contamination, and recovery.
- `scenario_batch_quality.csv`: scenario-specific available tons and commodity shares for each batch.
- `config.json`: facility-wide labor, quality-control, residue, unprocessed-material, and tail-risk settings.

## Operating Rules

The same line-opening, labor, and quality-control plan is used in all scenarios. Processing and sales decisions are scenario-specific.

Opened lines incur their fixed cost and must be assigned labor within the line's staffing range. Closed lines cannot receive labor, quality-control tests, or processing volume. The facility has a total labor-hour budget and a total quality-control test budget.

At least the required number of fiber, plastic, and container-capable lines must be opened so the plan does not depend on a single fragile technology family. Line families are listed in `sorting_lines.csv`; container-capable lines are those with family `metal`, `glass_metal`, or `mixed`.

A batch can only be processed on a line that accepts its stream. Wet batches cannot be processed on lines that disallow wet streams. High-contamination or mixed batches require enough quality-control tests on the line before they can be processed there.

In each scenario, a line's processed tons cannot exceed its scenario-adjusted capacity, and its labor use cannot exceed the labor hours assigned in the pre-shift plan. Each batch can be processed at most up to its scenario-specific available tons. Priority municipal batches with a positive `must_process_rate` must have at least that fraction processed in every scenario.

Recovered clean commodity tons depend on the processed batch, scenario quality shares, scenario recovery multiplier, and the line recovery table. Scenario sales for each commodity cannot exceed recovered clean tons or the scenario-adjusted contract cap. Contract floor shortfalls are allowed but penalized. Unprocessed material and processing residue also carry disposal or service penalties. A tail-risk penalty is charged on the worst priority-contract shortfall across scenarios.

## Submission Schema

Write `submissions/solution.csv` with exactly these columns:

```csv
row_type,line_id,scenario_id,batch_id,commodity_id,value
```

Use these row types:

- `open_line`: one row for every sorting line. `value` must be 0 or 1.
- `labor_hours`: one row for every sorting line. `value` is assigned labor hours.
- `qc_tests`: one row for every sorting line. `value` must be a nonnegative integer.
- `process`: scenario-specific tons from one batch processed on one line. Leave `commodity_id` blank.
- `sell`: scenario-specific clean commodity tons sold. Leave `line_id` and `batch_id` blank.

Processing quantities must use the 0.1-ton increment in `config.json`. Sales and staffing values may be decimal. You may omit zero-valued `process` and `sell` rows, but all first-stage rows are required.

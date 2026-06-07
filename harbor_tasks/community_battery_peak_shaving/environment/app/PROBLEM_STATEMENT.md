# Agent Brief: Community Battery Peak Shaving

You are helping a distribution utility dispatch community batteries for a one-day peak-shaving plan. Read `/app/PROBLEM_STATEMENT.md` and every file under `/app/data/`, build an optimization model, and submit all required files under `/app/submissions`.


# Community Battery Peak Shaving

A utility controls community batteries connected to several distribution feeders. It must schedule hourly battery charging and discharging using day-ahead load and rooftop-solar forecasts. The goal is to reduce the system peak while respecting site-level grid import limits, battery operating limits, reserve levels, and end-of-day readiness.

## Data

- `config.json`: efficiency, peak-charge, unserved-load, and tolerance settings.
- `battery_sites.csv`: battery capacity, initial state of charge, reserve minimum, charge/discharge limits, grid import limit, and cycling cost.
- `periods.csv`: ordered hourly periods and energy tariff.
- `site_period_load.csv`: base load, local solar, and critical-load quantity by site and period.

## Rules

For every site and period, load must be balanced with grid imports, solar, battery charge/discharge, and any unserved critical load. Unserved load may not exceed the listed critical-load quantity. State of charge carries forward over time, includes charge/discharge efficiency, must remain between reserve and capacity, and must end the day at the required readiness fraction. Grid imports, charge, and discharge must respect site limits.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,site_id,period,value`

Use `row_type=grid_import`, `charge`, `discharge`, `soc`, or `unserved`. Include positive operating values and enough SOC rows for the evaluator to audit the state trajectory.

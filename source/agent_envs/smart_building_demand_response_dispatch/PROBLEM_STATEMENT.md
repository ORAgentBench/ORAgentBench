# Smart Building Demand Response Dispatch

A campus building operator is responding to a grid flexibility event. The
building is divided into zones, and each event period has a requested kW
reduction from the grid operator. Each zone can shed flexible load during event
periods, but occupied zones accumulate comfort impact and shed energy must
rebound later.

Build a feasible, low-cost dispatch plan from the public data files. The plan
should choose zone-period shed quantities, zone-period rebound quantities, and
any unmet grid-request quantities.

## Planning Rules

For each period, total shed across zones plus any unmet request must cover the
grid operator's requested reduction. Unmet request is allowed but carries the
penalty in `data/config.json`.

Shed and rebound are reported by zone and period. Shed may not exceed the
zone-period maximum shed value. Rebound may not exceed the zone-period maximum
rebound value. After shedding, a zone's remaining load must stay at or above
its critical minimum load.

Comfort impact is charged only for shedding in occupied zone-periods. For each
zone, the comfort impact is shed divided by the zone's thermal mass score,
summed over occupied periods, and must stay within the zone's comfort budget.

Each zone has a rebound factor. Over the full event horizon, total rebound for
that zone must equal the rebound factor times total shed for that zone.
Rebound must follow prior shed: cumulative rebound through a period cannot
exceed the rebound factor times cumulative shed from earlier periods. This
means rebound cannot be scheduled before the shed that causes it, and same-
period rebound cannot be used to justify itself.

The objective is to minimize total operating cost. Costs include shed
discomfort penalties by zone, rebound energy costs by period, and unmet request
penalties from `data/config.json`.

## Data Files

- `data/config.json`: feasibility tolerance and unmet request penalty.
- `data/zones.csv`: zone group, thermal mass score, comfort budget, rebound
  factor, and shed penalty.
- `data/periods.csv`: event period order, requested reduction, energy price,
  and outdoor temperature context.
- `data/zone_period_load.csv`: zone-period baseline load, critical minimum
  load, maximum shed, maximum rebound, and occupancy flag.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the dispatch
  interpretation.
- `solve.py`: a runnable script that builds the dispatch plan from the public
  files.
- `solution.csv`: the submitted dispatch plan.
- `solve_log.md`: commands run, solve status, objective or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
row_type,zone_id,period,value
```

Allowed `row_type` values are:

- `shed`: kW shed by a zone in a period. Fill `zone_id` and `period`.
- `rebound`: kW rebound by a zone in a period. Fill `zone_id` and `period`.
- `unmet_request`: kW of grid request not met in a period. Leave `zone_id`
  blank and fill `period`.

Values must be finite nonnegative numeric quantities. Omit zero rows or include them
with value `0`; the evaluator aggregates rows by their valid dimensions.

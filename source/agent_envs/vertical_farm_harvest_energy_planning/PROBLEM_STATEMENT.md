# Vertical Farm Harvest Energy Planning

A vertical farm must decide when to harvest trays from active crop lots over
the next ten days. Each lot belongs to a crop and growing room, has a limited
number of available trays, and can be harvested only on listed feasible days.
Harvest timing affects yield, LED energy use, labor, and quality loss.

Build a feasible, low-cost harvest plan from the public data files. The plan
should decide lot-day harvest quantities and any crop-day shortage while
respecting harvest capacity, energy, labor, cooler, and service requirements.

## Planning Rules

Harvest rows are reported by lot, crop, and day. A lot may be harvested on a
day only if that lot-day pair appears in `data/harvest_options.csv`, and the
crop in the row must match the lot's crop. Across all days, harvested trays
from a lot may not exceed the lot's available trays.

Each growing room has a daily tray throughput limit. For every room and day,
the total trays harvested from lots in that room must stay within the room's
daily capacity.

Each day has limits for LED energy, harvest labor, and cooler intake. A harvest
option specifies the yield, LED energy, labor, and quality penalty per tray for
that lot and day. Daily LED energy, labor hours, and harvested kilograms sent
to the cooler must stay within the corresponding day limits.

Demand is tracked by crop and day. Harvested kilograms of a crop on a day plus
the submitted shortage for that crop and day must exactly match the listed
demand. Shortage is allowed, but it cannot exceed the portion implied by the
crop-day minimum service rate.

The objective is to minimize total operating cost. Costs include LED energy at
the day's energy price, lot-day quality penalties for harvested trays, and
shortage penalties by crop and day.

## Data Files

- `data/config.json`: feasibility tolerance.
- `data/days.csv`: day order, energy price, LED energy limit, harvest labor
  limit, and cooler capacity.
- `data/rooms.csv`: daily harvest throughput capacity by growing room.
- `data/crop_lots.csv`: lot crop, room, available trays, maturity window, and
  contextual yield/quality information.
- `data/harvest_options.csv`: feasible lot-day harvest options with yield,
  energy, labor, and quality penalty per tray.
- `data/crop_day_demand.csv`: crop-day demand, minimum service rate, and
  shortage penalty.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the harvest planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted harvest plan.
- `solve_log.md`: commands run, solve status, objective or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
row_type,lot_id,crop,day,value
```

Allowed `row_type` values are:

- `harvest`: trays harvested from a lot on a day. Fill `lot_id`, `crop`, and
  `day`.
- `shortage`: unmet demand for a crop on a day, measured in kilograms. Leave
  `lot_id` blank and fill `crop` and `day`.

Values must be nonnegative numeric quantities. Omit zero rows or include them
with value `0`; the evaluator aggregates rows by their valid dimensions.

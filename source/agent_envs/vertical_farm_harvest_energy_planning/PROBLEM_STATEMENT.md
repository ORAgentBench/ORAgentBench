# Vertical Farm Harvest Energy Planning

A vertical farm must decide when to harvest trays from active crop lots. Each lot has a maturity window and day-specific harvest options. The farm wants to satisfy crop demand while managing LED energy, labor, cooler capacity, and quality loss from harvesting later in the window.

## Data

- `days.csv`: daily energy price, LED energy limit, harvest labor, and cooler capacity.
- `rooms.csv`: per-room daily harvest throughput.
- `crop_lots.csv`: lot crop, room, available trays, maturity window, and expected tray yield.
- `harvest_options.csv`: valid lot-day harvest options with yield, LED energy, labor, and quality penalty.
- `crop_day_demand.csv`: crop demand, service floor, and shortage penalty by day.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,lot_id,crop,day,value`

Use `row_type=harvest` for trays harvested from a lot on a day, and `row_type=shortage` for unmet crop demand on a day.

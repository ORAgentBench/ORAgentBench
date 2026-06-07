# Portable Battery Swap Rebalancing

A micromobility operator runs portable battery swap kiosks for couriers and e-bikes. Each day, every kiosk faces forecast swap demand. The operator can deliver charged batteries from a depot, pick up depleted batteries, charge some depleted units onsite, and carry charged/depleted inventory forward.

The plan should minimize transport, energy, holding, and unmet-demand cost while meeting service floors and respecting kiosk capacity, charging limits, site energy limits, daily depot pools, and delivery/pickup limits.

## Data

- `config.json`: tolerance and depot-wide daily delivery/pickup pools.
- `kiosks.csv`: kiosk capacities, initial inventories, charger slots, energy per charge, and holding cost.
- `days.csv`: planning days and electricity prices.
- `swap_demand.csv`: forecast swaps, service floor, and unmet penalty.
- `kiosk_day_limits.csv`: kiosk-day energy, delivery, and pickup limits.
- `depot_lanes.csv`: per-battery delivery and pickup cost by kiosk.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,day,kiosk_id,value`

Use row types `deliver_charged`, `pickup_depleted`, `charge_onsite`, `charged_inventory`, `depleted_inventory`, and `unmet`.

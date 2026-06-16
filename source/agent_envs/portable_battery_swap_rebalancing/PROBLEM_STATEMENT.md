# Portable Battery Swap Rebalancing

You support a micromobility operator that runs portable battery-swap kiosks for couriers and e-bike riders. Each kiosk starts with some charged batteries ready for customers and some depleted batteries waiting to be charged or picked up. Over the planning horizon, the operator must decide how to use depot deliveries, depleted-battery pickups, onsite charging, and local inventory to keep service reliable without overloading small kiosk sites.

The goal is to create a low-cost rebalancing plan across all kiosks and days in the data packet. Charged deliveries and depleted pickups create transport cost, onsite charging uses electricity, carried batteries consume local storage, and unmet swaps are penalized. The plan should coordinate the depot's daily pools with each kiosk's local limits instead of planning every kiosk as if it had unlimited logistics support.

## Operating Context

Swap demand is listed by kiosk and day. A served swap consumes one charged battery at the kiosk and creates one depleted battery. If the plan cannot serve all forecast swaps, it must record unmet demand, while still respecting the minimum service rate for that kiosk-day.

Charged batteries can be delivered from the depot. Depleted batteries can be picked up and removed from the kiosk. A kiosk can also charge depleted batteries onsite, turning them into charged batteries during the same day. Onsite charging is limited by charger slots and by the site energy allowance for that day; electricity cost depends on the daily price and the kiosk's energy requirement per charge.

At the end of each day, the plan reports charged and depleted inventory at every kiosk. These inventories carry forward into the next day. Charged and depleted batteries have separate kiosk capacities, and depleted inventory receives a lower holding-cost weight because it is not customer-ready but still occupies operational space.

The depot has a daily network-wide pool for charged-battery deliveries and a separate daily pool for depleted-battery pickups. Each kiosk-day also has local delivery and pickup limits that represent curb access, staff availability, and storage handling capacity.

## Submission Format

Write the final plan to:

```text
/app/submissions/solution.csv
```

The file must use exactly this header:

```csv
row_type,day,kiosk_id,value
```

Use nonnegative values and omit zero-valued rows except where reporting ending inventories is helpful for auditability. Supported row types are:

- `deliver_charged`: charged batteries delivered from the depot to a kiosk on a day.
- `pickup_depleted`: depleted batteries picked up from a kiosk on a day.
- `charge_onsite`: depleted batteries charged onsite at a kiosk on a day.
- `charged_inventory`: end-of-day charged inventory at a kiosk.
- `depleted_inventory`: end-of-day depleted inventory at a kiosk.
- `unmet`: forecast swaps not served at a kiosk on a day.

Also write the required model, solver, and solve-log artifacts described in `/app/instruction.md`.

## Data Packet

- `config.json`: feasibility tolerance and depot-wide daily delivery and pickup pools.
- `kiosks.csv`: kiosk district, charged and depleted storage capacities, initial inventories, charger slots, energy use per onsite charge, and holding cost.
- `days.csv`: day order and electricity price.
- `swap_demand.csv`: forecast swaps, minimum service rate, and unmet-swap penalty by kiosk and day.
- `kiosk_day_limits.csv`: kiosk-day energy allowance, delivery limit, and pickup limit.
- `depot_lanes.csv`: per-battery delivery and pickup cost between the depot and each kiosk.
- `submissions/solution_template.csv`: example output header.

## Planning Intent

A feasible plan should read like a daily operations ledger. For each kiosk and day, charged inventory begins from the previous day's carried stock, then increases through deliveries and onsite charging, and decreases through served swaps. Depleted inventory begins from the previous day's carried stock, increases when swaps are served, and decreases through depot pickup and onsite charging.

Service should be protected first: unmet demand is allowed only within the published service floor and carries the listed penalty. Logistics decisions must fit both the depot-wide delivery and pickup pools and the kiosk-day local limits. Onsite charging is attractive when transport is expensive or depleted stock is high, but it must stay within charger and energy availability. Ending inventories should stay inside their separate charged/depleted capacities and will drive holding cost in the objective.

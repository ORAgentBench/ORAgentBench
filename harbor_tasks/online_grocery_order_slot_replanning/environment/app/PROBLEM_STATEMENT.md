# Problem Statement

A grocery retailer offers same-day attended delivery in a city with three fulfillment centers and four two-hour delivery slots. Orders arrive online through the day. When an order is visible in the current wave, the retailer must decide whether to offer same-day delivery and, if accepted, choose a fulfillment center and delivery slot.

Accepted orders earn margin but consume picking labor, chilled totes when needed, van cube, and driver time. Rejected orders create customer-service penalties. Opening a fulfillment-center/slot dispatch also creates a fixed operating cost.

You are running same-day fulfillment control for an online grocery retailer. Customer orders arrive during the operating day, and each wave requires an immediate accept/reject decision plus assignment of accepted orders to a fulfillment center and a delivery slot.

This is an online rolling-planning task. At the first step, only the first wave of orders is visible. Later instructions may reveal additional orders and updated operating conditions. Keep previously communicated customer decisions consistent with the rules in the problem statement.

## Data

Read every file in `/app/data`.

- `orders.csv`: currently visible orders. Each row gives the reveal wave, delivery zone, requested and latest allowable delivery slot, service tier, margin, rejection penalty, picking time, cube, chilled tote need, and whether a prior accepted order may be moved later.
- `fulfillment_centers.csv`: fulfillment-center IDs and operating costs.
- `delivery_slots.csv`: delivery-slot IDs, clock windows, cutoff wave, and relative lateness penalty strength.
- `zones.csv`: service zones and minimum acceptance rates by wave.
- `capacity_by_wave.csv`: wave-specific picker minutes, driver minutes, chilled tote, and cube capacity for each fulfillment-center/slot pair.
- `fc_zone_travel.csv`: delivery time and variable delivery cost for each fulfillment center, zone, and slot.
- `order_fulfillment_eligibility.csv`: which fulfillment centers may serve each visible order, plus any handling surcharge.
- `dispatch_zone_mix_rules.csv`: wave-specific limits on how many delivery zones may be grouped into one fulfillment-center/slot dispatch, including whether the dispatch must include the center's home zone when it serves multiple zones.
- `current_wave.json`: the current online decision wave.

## Rules

Submit one row for every order currently visible in `orders.csv` and no rows for hidden future orders.

An accepted order must be assigned to an eligible fulfillment center and to a delivery slot no earlier than its requested slot and no later than its latest slot. The delivery slot must still be open for the wave in which the order is revealed. Premium orders visible in the current data must be accepted.

For every fulfillment-center/slot pair, accepted orders must fit within the current wave's picking labor, driver time, chilled tote, and cube capacities. Driver time and delivery cost depend on the order's zone, fulfillment center, and slot. Dispatches also have route-mix rules: for each fulfillment-center/slot pair, the accepted orders may cover only a limited number of active delivery zones, and multi-zone dispatches must include the center's home zone when the public rule requires it.

Each zone has a minimum acceptance rate for the current wave. The rate is applied to all currently visible orders in that zone.

Online commitments matter. In later waves, orders that were rejected in an earlier submitted plan cannot become accepted. Orders that were accepted earlier must remain accepted. A previously accepted order may change fulfillment center or slot only if its order row allows changes and the old slot has not already crossed its cutoff. Any allowed change incurs the order's change penalty.

## Objective

Maximize net operating contribution: accepted-order gross margin minus picking, delivery, handling, dispatch, lateness, rejection, and allowed-change costs. Feasibility is more important than squeezing the last small improvement.

## Current required artifacts

For the current wave 1 planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
order_id,decision,fulfillment_center,delivery_slot
```

Use `accept` or `reject` in the `decision` column. For rejected orders, leave `fulfillment_center` and `delivery_slot` blank. For accepted orders, use valid IDs from the public data.

Rejected rows should leave the last two columns blank. Accepted rows must name one valid fulfillment center and one valid delivery slot.

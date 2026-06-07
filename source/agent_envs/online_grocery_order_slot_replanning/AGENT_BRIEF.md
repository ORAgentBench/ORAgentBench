# Online Grocery Order Slot Replanning

You are running same-day fulfillment control for an online grocery retailer. Customer orders arrive during the operating day, and each wave requires an immediate accept/reject decision plus assignment of accepted orders to a fulfillment center and a delivery slot.

This is an online rolling-planning task. At the first step, only the first wave of orders is visible. Later instructions may reveal additional orders and updated operating conditions. Keep previously communicated customer decisions consistent with the rules in the problem statement.

Work only inside `/app`. Do not use the internet or hidden verifier files.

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

## Planning expectations

Build a good feasible plan quickly, then improve contribution margin if time remains. The public data is medium-sized rather than tiny, and later waves add new orders while preserving prior customer-facing commitments. A direct MIP is reasonable, but do not assume a slow monolithic formulation is the only path. Good agents may combine a compact assignment model with greedy construction, capacity and dispatch-zone repair, local reassignment, or short time-limited exact solves.

The verifier values feasible online decisions first. It then scores the net operating contribution after delivery value, picking effort, delivery effort, dispatch fixed costs, rejection penalties, lateness, and allowed change penalties.

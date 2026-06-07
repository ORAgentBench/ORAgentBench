# Dynamic Supply Disruption Replanning

You are planning an eight-week regional supply network for a manufacturer of medical logistics products. The network has three plants, four distribution centers, multiple product families, regular regional customers, and one strategic account.

This is a rolling planning exercise. At the start of the task you are in week 0 and must create an initial robust plan for weeks 1-8. If a later instruction announces that time has advanced, keep already-executed weeks fixed, read the then-current data packet, and plan only the remaining weeks named in that instruction.

Work only with the files under `/app`. Do not use the internet or hidden verifier files.

## Current required artifacts

For the current week 0 planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Each CSV plan must use this exact header:

```csv
variable,week,item,from,to,quantity
```

Allowed variables are:

- `setup`: quantity should be 0 or 1 for a plant-product setup in a week.
- `produce_regular`: product tons made on regular time at a plant.
- `produce_overtime`: product tons made on overtime at a plant.
- `ship_plant_dc`: product tons shipped from a plant to a distribution center.
- `ship_dc_customer`: product tons shipped from a distribution center to a customer.
- `transfer_dc`: product tons transferred between distribution centers.
- `inventory`: end-of-week product inventory at a distribution center.
- `shortage`: unmet customer demand for a product in a week.
- `emergency_material`: emergency material tons purchased for a plant in a week.

Use product IDs in `item` for product-related rows and material IDs for `emergency_material`. Use the `from` and `to` columns as natural locations for each variable. Leave unused endpoint fields blank.

## Planning expectations

The initial plan should be robust enough for normal demand uncertainty and regular material risk. It should maintain the required service levels, respect plant run rules, use only feasible lanes, observe material availability, and carry realistic distribution-center buffer stock.

When a later instruction is provided, read all current data files again. Some data tables may have changed. The verifier will carry forward inventory state from any executed weeks, so do not assume the week 0 initial inventory after time advances.

Already-executed weeks cannot be changed. If later data files describe released near-term commitments or in-transit receipts, account for them explicitly. If a later instruction introduces event-specific priorities, address them while still preserving the broader network service commitments.

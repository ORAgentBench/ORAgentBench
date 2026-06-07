# Platelet Inventory Rotation

You support a regional hospital network that shares a daily supplier allocation for platelet units. Platelets have a five-day usable life, so the plan must decide how much fresh supply to order, which age buckets to transfuse, what inventory to carry into the next day, and when unavoidable expiry or shortage must be recorded.

The goal is to create a low-cost, clinically safe rotation plan across all hospitals and days in the data packet. Orders are expensive, shortages are heavily penalized, older units create expiry risk, and ending inventory consumes limited hospital storage. The plan should keep enough reserve stock at each hospital while meeting each day's minimum service expectation.

## Operating Context

Each hospital starts the horizon with platelet inventory split into age buckets `1` through `5`, where age `1` is freshest and age `5` is the last usable day. Fresh units ordered on a day arrive as age `1` inventory and may be transfused that same day. Units that are not transfused and are still young enough roll forward by one age bucket overnight. Age `5` units cannot be carried into the next day; any age `5` units not transfused that day are recorded as waste.

Daily demand is listed by hospital. Transfusions from all age buckets plus any recorded shortage should cover that day's forecast demand. The minimum service rate in the demand table limits how much of that demand may remain short. At the end of each day, each hospital's carried inventory must fit in its storage capacity and should maintain the reserve level required for clinical readiness.

The shared supplier has a network-wide capacity each day, so total orders across hospitals cannot exceed the daily allocation. The cost tradeoff includes hospital-specific order cost, shortage penalty, daily holding cost for carried inventory, and the day-specific waste penalty for expired units.

## Submission Format

Write the final plan to:

```text
/app/submissions/solution.csv
```

The file must use exactly this header:

```csv
row_type,day,hospital_id,age,value
```

Use nonnegative values and omit zero-valued rows. Supported row types are:

- `order`: fresh platelet units ordered for a hospital and day. Leave `age` blank.
- `transfuse`: units transfused from a specific age bucket. Use age `1` through `5`.
- `ending`: end-of-day inventory carried from a specific age bucket. Use age `1` through `4`; age `5` should be used or wasted that day.
- `waste`: expired units from age `5`. Use age `5`.
- `shortage`: unmet demand for a hospital and day. Leave `age` blank.

Also write the required model, solver, and solve-log artifacts described in `/app/instruction.md`.

## Data Packet

- `config.json`: feasibility tolerance and platelet shelf-life setting.
- `hospitals.csv`: hospital service line, storage capacity, per-unit order cost, shortage penalty, holding cost, and required reserve stock.
- `days.csv`: day order, shared supplier capacity, and waste penalty.
- `demand.csv`: daily hospital demand forecast and minimum service rate.
- `initial_inventory.csv`: starting platelet units by hospital and age bucket.
- `submissions/solution_template.csv`: example output header.

## Planning Intent

A feasible plan should behave like an auditable blood-bank ledger. For every hospital and day, available units come from the previous day's aged inventory plus any fresh order. Transfused units reduce the available bucket they come from, younger ending inventory becomes one day older overnight, and fifth-day inventory leaves the system through transfusion or expiry.

Shortage is allowed only as a last-resort accounting variable and must remain within the daily service floor. Reserve stock is checked after the day's transfusions, expiry, and aging. Because all hospitals draw from the same supplier allocation, the plan should coordinate ordering across the network rather than treating each hospital in isolation.

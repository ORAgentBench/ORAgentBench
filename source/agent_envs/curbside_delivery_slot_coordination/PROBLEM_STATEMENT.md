# Curbside Delivery Slot Coordination

A city logistics office is coordinating curb reservations for parcel, grocery, and pharmacy deliveries. Each delivery job needs one curb and one time slot, or it may be left unserved with a penalty. Curb capacity is measured in loading minutes and varies by curb and slot because of bus lanes, school pick-up windows, and temporary construction.

The plan should minimize operating and penalty cost while respecting job time windows, curb-job eligibility, refrigerated-delivery compatibility, curb-slot loading-minute capacity, and each curb's daily visit limit.

## Data

- `config.json`: tolerance and cost multipliers.
- `curbs.csv`: curb district, bay count, daily visit limit, and permit cost.
- `slots.csv`: ordered time slots and congestion multiplier.
- `curb_slot_capacity.csv`: available loading minutes by curb and slot.
- `delivery_jobs.csv`: delivery district, package count, dwell time, time window, priority, temperature flag, and unserved penalty.
- `job_curb_eligibility.csv`: feasible job-curb pairs with walk time, handling cost, and refrigerated compatibility.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`row_type,job_id,curb_id,slot_id,value`

Use `row_type=assignment` for assigned jobs and `row_type=unserved` for jobs left unserved. Assignment and unserved values should be 1 for selected decisions.

# Curbside Delivery Slot Coordination

A city logistics office is coordinating curb reservations for same-day parcel, grocery, and pharmacy deliveries. Each delivery job needs one feasible curb and one time slot, or it may be left unserved with a penalty. Curb capacity is measured in loading minutes and varies by curb and slot because of bus lanes, school pick-up windows, temporary construction, and congestion.

Choose a service decision for every delivery job. A job may be assigned to one eligible curb during one slot inside its time window, or marked unserved. The plan should minimize operating and penalty cost while respecting job time windows, curb-job eligibility, refrigerated-delivery compatibility, curb-slot loading-minute capacity, and each curb's daily visit limit.

## Planning Rules

- Every delivery job must have exactly one selected outcome: either one curb-slot assignment or one unserved marker.
- A job may only be assigned to a curb listed for that job in `job_curb_eligibility.csv`.
- Assigned slots must fall between the job's earliest and latest allowed slots, inclusive.
- Temperature-controlled jobs may only use eligible curbs marked as temperature compatible.
- A curb may not receive more visits over the day than its daily visit limit.
- For each curb and slot, the total dwell minutes of assigned jobs must fit within the listed loading-minute capacity.
- Assignment cost includes the eligible job-curb handling cost, walking effort based on walk minutes and package count, slot congestion burden based on dwell time, curb permit cost per visit, and a priority-weighted lateness cost for slots later than the job's earliest slot.
- If a job is left unserved, the penalty is scaled by that job's priority weight.

## Data

- `config.json`: numerical feasibility tolerance and cost multipliers for walking effort and priority-weighted lateness.
- `curbs.csv`: curb district, bay count, daily visit limit, and permit cost per visit.
- `slots.csv`: ordered time slots, start times, and congestion multipliers.
- `curb_slot_capacity.csv`: available loading minutes by curb and slot.
- `delivery_jobs.csv`: job district, package count, dwell minutes, time window, priority weight, temperature-control flag, and unserved penalty.
- `job_curb_eligibility.csv`: feasible job-curb pairs with walking time, handling cost, and refrigerated-compatibility flag.

## Submission

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
row_type,job_id,curb_id,slot_id,value
```

Use `assignment` rows for selected curb-slot reservations with value `1`. Use `unserved` rows for jobs left unserved; unserved rows must leave `curb_id` and `slot_id` blank and use value `1`. Omit zero-valued rows.

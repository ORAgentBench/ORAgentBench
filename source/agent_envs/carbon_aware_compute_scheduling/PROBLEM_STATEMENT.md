# Carbon-Aware Compute Scheduling

A cloud platform has a portfolio of AI inference, analytics, data engineering, and training jobs that can be shifted within a short planning window. The operator wants to place each workload in one data-center region and start it at one allowed hourly slot while respecting deadlines, regional capacity, latency, and data-residency commitments.

The plan should minimize operating cost, carbon cost, data-transfer latency cost, and the business cost of waiting later in the allowed window. Some batch-like workloads are flexible enough to support a portfolio-level green-shift commitment; their energy should be scheduled with a sufficiently high average green score.

## Data

- `config.json`: cost weights, green-shift target, solver tolerance, and gap target.
- `workloads.csv`: workload class, duration, power draw, earliest start, deadline, priority, data-residency, latency limit, and whether the workload counts toward the green-shift commitment.
- `regions.csv`: region names, grid zones, latency baselines, residency label, and operating multiplier.
- `time_slots.csv`: ordered hourly slots.
- `region_slot_capacity.csv`: available compute power by region and slot, net of maintenance reservations.
- `region_slot_environment.csv`: carbon intensity, electricity price, and green score by region and slot.
- `workload_region_eligibility.csv`: permitted workload-region pairs, including latency and transfer cost.

## Rules

Every workload must be assigned exactly once. A workload may only use an eligible region, must start no earlier than its earliest slot, and must finish by its deadline. During every slot that a workload occupies, the assigned region must have enough net compute capacity for all active workloads. The average green score of energy used by green-flexible workloads must meet the target in `config.json`.

## Submission Schema

Write `/app/submissions/solution.csv` with columns:

`workload_id,region_id,start_slot`

Include exactly one row for every workload.

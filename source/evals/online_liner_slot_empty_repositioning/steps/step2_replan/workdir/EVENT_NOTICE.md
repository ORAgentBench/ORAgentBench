# Event Notice

A berth-labor slowdown at Singapore and Kaohsiung is now confirmed, two vessel legs have lower usable capacity, and a second packet of booking requests is visible.

The disruption also activated two operational control tables in `/app/data/`:

- `protected_slots.csv`: contract and premium service blocks that must remain protected on specific legs despite the disruption.
- `transfer_limits.csv`: temporary DG1 and reefer transshipment handling caps at SGN and SIN.

Reread those files before repairing the prior plan.

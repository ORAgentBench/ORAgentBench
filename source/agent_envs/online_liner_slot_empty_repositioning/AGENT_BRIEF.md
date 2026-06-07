# Online Liner Slot and Empty Container Repositioning

You are the network control desk for an intra-Asia liner service. Booking requests arrive over several decision steps. At each step, use only the requests and event notice currently visible in `/app`.

Work only inside `/app`. Do not use the internet or hidden verifier files.

## Current required artifacts

For the initial planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
row_type,item_id,decision,leg_id,port_id,day,container_type,quantity_teu
```

Use these row types:

- `booking_decision`: one row for every visible booking. `item_id` is the booking id and `decision` is `accept` or `reject`.
- `booking_leg`: for each accepted booking, list the ordered vessel legs carrying that booking. `item_id` is the booking id, `decision` is `load`, `leg_id` is the leg, and `quantity_teu` equals the booking TEU.
- `empty_move`: optional empty-container repositioning moves. Use a unique `item_id`, `decision=move`, a valid `leg_id`, `container_type`, and `quantity_teu`.
- `lease`: optional emergency leased containers. Use a unique `item_id`, `decision=lease`, `port_id`, `day`, `container_type`, and `quantity_teu`.

## Planning expectations

Build a feasible network plan quickly, then improve profit if time remains. This is a medium-sized online multi-step network optimization problem, not a small assignment. A plain monolithic MIP can struggle within the five-minute solve limit because booking acceptance, path selection, vessel capacity, empty-container inventory, leasing, reefer plugs, DG1 limits, service floors, and frozen replanning commitments interact across time.

Good approaches may use a time-expanded network formulation, column generation over feasible booking paths, rolling-horizon repair acceptance with inventory repair, local search over high-value bookings, restricted MIPs on congested legs, or a hybrid exact-plus-heuristic method. Later event packets may replace booking, vessel-leg, and port-day tables and may add protected-slot, transfer-limit, booking path-eligibility, customs-inspection, or special booking-handling tables, so always reread every visible file before reusing a prior script. Feasibility comes first; the verifier then scores profit after revenue, rejection penalties, empty repositioning, leasing, holding, carbon, customs inspection, and change costs.

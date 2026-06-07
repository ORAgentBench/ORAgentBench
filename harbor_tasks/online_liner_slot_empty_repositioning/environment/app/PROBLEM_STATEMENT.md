# Online Liner Slot and Empty Container Repositioning

A liner carrier must decide which visible booking requests to accept, how accepted containers move across scheduled vessel legs, and how empty containers are repositioned or leased so later loading promises can be met. The business goal is to maximize operating profit while honoring operational commitments in a changing online environment.

At the initial step, only the first booking packet and the initial vessel/port conditions are visible. Later steps may add bookings and operational notices. Do not assume future events before they appear.

You are the network control desk for an intra-Asia liner service. Booking requests arrive over several decision steps. At each step, use only the requests and event notice currently visible in `/app`.

## Data

- `data/ports.csv`: initial empty stocks by container type, yard capacity, reefer plug capacity, gate limits, and holding costs.
- `data/vessel_legs.csv`: scheduled vessel legs, departure and arrival days, TEU capacity, reefer plug capacity, and DG1 segregation limits.
- `data/bookings.csv`: currently visible booking requests, including origin, destination, container type, TEU, acceptable service days, revenue, rejection penalty, priority, hazmat class, medical flag, and replanning change penalty.
- `data/port_day_limits.csv`: day-specific gate, yard, and reefer-plug limits. These override default port limits for the listed days.
- `data/empty_reposition_costs.csv`: per-leg cost and carbon accounting for optional empty moves.
- `data/lease_options.csv`: emergency lease availability and cost by port, day, and container type.
- `data/service_rules.csv`: minimum acceptance rates by priority group.
- `data/protected_slots.csv`, when present after an event notice: leg-specific reserved slot blocks for priority groups that must still be honored after a disruption.
- `data/transfer_limits.csv`, when present after an event notice: daily transshipment handling caps for reefer or DG1 cargo at disrupted ports.
- `data/special_booking_rules.csv`, when present after an event notice: booking-level handling rules such as direct-sailing requirements for validated medical cold-chain loads.
- `data/booking_path_rules.csv`: booking-level path eligibility, including maximum transshipments, direct-sailing flags, permitted service loops, customs group, and cold-chain preclearance flags.
- `data/customs_inspection_windows.csv`: port/day/customs-group inspection capacity and inspection cost, including a separate medical reefer preclearance limit.
- `data/current_step.json`: the current online step, day, and frozen commitment window.
- `EVENT_NOTICE.md`: the currently visible operating update.

## Hard operating rules

Every visible booking must have exactly one accept/reject decision. Accepted bookings must be routed from their origin to destination using a time-feasible ordered chain of vessel legs. The TEU loaded on every booking leg must match the booking size. Rejected bookings must not have booking-leg rows.

Vessel capacity is shared by accepted loaded containers and optional empty moves. Reefer containers also consume reefer plug capacity on the vessel leg. DG1 bookings consume the leg's DG1 segregation limit.

Empty containers are consumed at an accepted booking's origin on its first loaded leg. The container becomes available again at the destination after the final loaded leg arrives; reefers have one extra release day. Empty repositioning moves consume empty stock at the origin leg departure and create stock at the destination leg arrival. Emergency leases create stock only within the published lease limit. Inventory must never go negative, yard inventory must stay within yard capacity, and reefer inventory must stay within reefer plug capacity.

Port gate-in and gate-out limits apply by port and day. Loaded bookings, empty moves, container releases, and leases all count against the relevant daily gate limits.

Medical reefer bookings are mandatory once visible. Each priority group must meet its published minimum acceptance rate among visible bookings.

Event-specific protected slot, transfer-capacity, and booking-handling tables are hard rules once they appear in `/app/data/`. Protected slots reserve a minimum amount of leg capacity for the listed priority group. Transfer limits cap reefer or DG1 transshipment volume through the listed port/day. Special booking rules may require a booking to be accepted or limit how many vessel legs may appear in its path. Booking path rules further restrict transshipment count and service-loop eligibility for cargo whose customer, alliance commitment, customs status, or cold-chain handling does not allow arbitrary rerouting.

Accepted bookings consume customs inspection capacity at export, at transshipment ports, and at import. Cold-chain preclearance can require inspection before departure and medical reefers use the medical reefer sublimit where published.

In replanning steps, decisions and paths that fall inside the frozen window from the previous accepted plan must be preserved. Non-frozen accepted commitments may be rerouted or changed, but the verifier charges change penalties.

## Objective

The verifier maximizes profit. It adds accepted booking revenue and subtracts rejection penalties, empty repositioning costs, emergency leasing costs, container holding costs, carbon charges, customs inspection costs, and non-frozen replanning change penalties.

## Current required artifacts

For the initial planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV (`initial_plan.csv`) must use this exact header:

```csv
row_type,item_id,decision,leg_id,port_id,day,container_type,quantity_teu
```

Use these row types:

- `booking_decision`: one row for every visible booking. `item_id` is the booking id and `decision` is `accept` or `reject`.
- `booking_leg`: for each accepted booking, list the ordered vessel legs carrying that booking. `item_id` is the booking id, `decision` is `load`, `leg_id` is the leg, and `quantity_teu` equals the booking TEU.
- `empty_move`: optional empty-container repositioning moves. Use a unique `item_id`, `decision=move`, a valid `leg_id`, `container_type`, and `quantity_teu`.
- `lease`: optional emergency leased containers. Use a unique `item_id`, `decision=lease`, `port_id`, `day`, `container_type`, and `quantity_teu`.

The current step instruction lists the exact output filename.

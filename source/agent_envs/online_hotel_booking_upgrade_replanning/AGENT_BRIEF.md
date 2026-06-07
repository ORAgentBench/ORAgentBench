# Online Hotel Booking Upgrade Replanning

You are the revenue manager for a city hotel. Booking requests arrive online before a seven-night high-demand period. In each wave, you must decide which visible requests to accept and which room type each accepted request will occupy for its whole stay.

This is a rolling online task. At the first step only the first wave of booking requests is visible. Later instructions may reveal additional requests and updated hotel capacity information. Previously communicated booking decisions must remain consistent with the rules in the problem statement.

Work only inside `/app`. Do not use the internet or hidden verifier files.

## Current required artifacts

For the current wave 1 planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
request_id,decision,assigned_room_type
```

Use `accept` or `reject` in the `decision` column. For rejected requests, leave `assigned_room_type` blank. For accepted requests, assign one valid room type from the public data.

## Planning expectations

The instance is meant to be realistic but not research-hard. A compact binary assignment model should usually work, and a good feasible-first heuristic with repair can also perform well. Be careful with multi-night room capacity, allowed upgrades, accessibility capacity, breakfast limits, aggregate and room-team housekeeping limits, channel service targets, and prior online commitments in later waves.

The verifier scores feasibility first and then net booking contribution after room revenue, operating costs, rejection penalties, upgrade compensation, and allowed reassignment penalties.

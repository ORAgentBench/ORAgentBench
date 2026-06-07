# Online Field Service Repair Dispatch

You are managing same-day telecom field repair during a metro outage day. Repair tickets arrive in waves. At the current step, only the currently visible tickets and operating updates may be used.

Work only inside `/app`. Do not use the internet or hidden verifier files.

## Current required artifacts

For the initial wave 1 planning step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
ticket_id,decision,primary_technician,assistant_technician,start_minute
```

Use `schedule` or `defer` in the `decision` column. Deferred tickets must leave technician and start fields blank. Scheduled one-person tickets must leave `assistant_technician` blank. Scheduled two-person tickets must name a distinct assistant technician.

## Planning expectations

Build a good feasible dispatch quickly, then improve total operating cost if time remains. This is a medium-sized online technician routing and scheduling problem, not a tiny assignment puzzle. A plain monolithic time-indexed MIP may struggle under the five-minute solve limit because route sequencing, skill eligibility, van spare parts, two-technician synchronization, precedence, and frozen commitments interact.

Good approaches may use rolling-horizon repair, insertion heuristics, route-based local search, decomposition by region, a compact restricted MIP, or a hybrid that first constructs a feasible dispatch and then repairs costly routes. Later event packets may add access windows and regional staging caps, so check every data file newly visible in `/app/data/` before reusing a prior solve script. Feasibility comes first; the verifier then scores travel, service labor, overtime, lateness, deferral, and replanning-change cost.

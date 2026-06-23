# Problem Statement

A telecom operator must dispatch field technicians to repair customer-facing network faults during a single operating day. Tickets are revealed in waves as monitoring, customer calls, and upstream network diagnosis arrive. Your plan at each wave must cover every currently visible ticket and must respect customer-facing commitments made in earlier waves.

You are managing same-day telecom field repair during a metro outage day. Repair tickets arrive in waves. At the current step, only the currently visible tickets and operating updates may be used.

## Goal

Minimize the total operating cost of the current dispatch plan. Cost includes technician travel, service labor, overtime, SLA lateness, deferred-ticket penalties, and penalties for changing previously communicated repair appointments that are not yet frozen.

## Operational Rules

- Each visible ticket must appear exactly once in the current plan.
- Priority `P1` tickets must be scheduled. Lower-priority tickets may be deferred, but deferral is costly and regional service floors still apply.
- A scheduled ticket must use a primary technician with the required skill. Some
  tickets require a bucket truck, a second technician, a secondary skill, or a
  senior technician on the crew. High-risk two-person work must include at least
  one technician in the roster's highest seniority tier.
- The primary technician's proficiency determines repair duration. Skill level 1
  uses 128% of the listed base service time, level 2 uses the base time, and
  level 3 uses 83%; round the resulting duration up to a whole minute.
- Each technician starts from a home node, follows a time-feasible route, and returns home within the regular shift plus the allowed overtime limit.
- Travel time between consecutive jobs comes from `travel_times.csv`.
- Ticket start times must be no earlier than their release times. In a later
  wave, newly planned work that is not already frozen may not start before the
  current replanning time. Finishing after the SLA due minute is allowed only
  until the hard deadline and creates lateness cost.
- Tickets with a predecessor must start at least 15 minutes after the predecessor
  repair finishes so that completion can be verified.
- The primary technician's van stock is consumed by scheduled tickets. Replenishments are available only after their wave is visible.
- Each region has a minimum service floor for currently visible `P1` and `P2` tickets.
- In later waves, scheduled work that falls inside the frozen window cannot be
  changed. Previously promised but not-yet-frozen work may move, but changing
  either technician or moving the start by more than 20 minutes incurs the
  ticket's change penalty. A previously scheduled ticket cannot be deferred
  later.
- Later emergency notices may add ticket-specific access windows, such as
  utility-clearance, police escort, or building-security release windows.
  Scheduled work subject to such a notice must start within an available access
  window.
- Later emergency notices may also add regional staging limits when road-control
  teams, substations, or secure buildings can host only a small number of active
  crews at once. Simultaneous active jobs must respect every published regional
  crew cap during the affected interval.

## Data Files

- `technicians.csv`: technician homes, shifts, overtime limits, skill levels, vehicle equipment, labor rates, and initial van stock.
- `tickets.csv`: currently visible repair tickets, locations, priorities, release/SLA/deadline times, required crew capabilities, parts, and penalties.
- `travel_times.csv`: directed travel minutes between visible technician homes and ticket nodes.
- `spare_replenishments.csv`: extra van stock that has arrived by the current wave.
- `region_policies.csv`: regional service-floor requirements for visible high-priority work.
- `current_wave.json`: the current wave, current time, and freeze cutoff.
- `access_windows.csv`, when present: ticket-level emergency access windows released by the current event.
- `crew_staging_limits.csv`, when present: temporary regional limits on simultaneous active repair crews.

Later steps may reveal new tickets and operating updates through an event notice and updated data files.


## Current required artifacts

For the initial step, write:

- `/app/submissions/model_initial.md`
- `/app/submissions/solve_initial.py`
- `/app/submissions/initial_plan.csv`
- `/app/submissions/solve_log_initial.md`

Every plan CSV must use this exact header:

```csv
ticket_id,decision,primary_technician,assistant_technician,start_minute
```

Use valid IDs from the public data. `start_minute` is an integer number of minutes after the start of the dispatch day.
Use `schedule` or `defer` in the `decision` column. Deferred tickets must leave technician and start fields blank. Scheduled one-person tickets must leave `assistant_technician` blank. Scheduled two-person tickets must name a distinct assistant technician.

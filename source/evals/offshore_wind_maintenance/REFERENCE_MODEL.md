# Reference Model: Offshore Wind Maintenance Dispatch

The reference model is a mixed-integer dispatch model over weather-approved
route patterns and work-order assignments.

Main decisions:

- select at most one route pattern for each vessel and day;
- assign each mandatory work order exactly once;
- optionally assign preventive work orders;
- account for skill overtime and same-turbine co-visit setup savings.

Feasibility is enforced through public route coverage, route capability,
weather access score, work-order date windows, vessel productive hours, vessel
technician berths, vessel deck-spare units, daily spare inventory, rolling
vessel fatigue limits, and daily skill pools.

The objective minimizes route cost, lateness penalties, preventive deferral
penalties, downtime/risk costs, and overtime cost, net of valid same-day
preventive and string-level opportunity credits.

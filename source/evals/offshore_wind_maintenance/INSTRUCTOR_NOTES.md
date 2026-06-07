# Instructor Notes

This task is adapted from recent offshore wind opportunistic maintenance and
vessel-routing literature. The public benchmark data is synthetic but keeps the
operational structure: weather-limited routes, cable-capable vessel-days,
mandatory corrective work, optional preventive work, technician pools, spare
staging, and same-turbine opportunity credits.

Expected modeling challenges:

- agents must model route pattern selection and work assignment jointly;
- optional work is not simply always good because it consumes route, crew, and
  spare capacity;
- cable work requires cable-capable route patterns;
- co-visits reduce vessel work hours but not technician-hour pool usage;
- technician berth capacity is a headcount-style constraint by skill mix, while
  technician pool availability is checked in technician-hours.
- route access scores filter access-sensitive work beyond simple turbine
  coverage;
- vessel fatigue creates rolling two-day coupling between route selections;
- cable anchor jobs can create string-level opportunity credits for nearby
  same-day work.

Public docs deliberately avoid algebraic model structure and reference
objective values.

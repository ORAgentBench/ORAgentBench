# Instructor Notes

This task is intended to test L5 routing and matheuristic judgment, not only
MIP syntax. The public rules are all enforced by the evaluator. The route event
format makes feasibility auditable while still requiring the agent to reason
about sequencing, unloading, charging, and risk.

The strengthened version adds vehicle priority-class permits, facility receiving
windows with dock/weight caps, and clinic-pair co-loading conflicts. Potential
future hardening ideas: add two-day rolling waste carryover, charger plug
time-slot capacity, treatment-line startup calendars, live transfer between
vehicles, or scenario-specific clinic demand surges with a recourse route file.

# Semiconductor Ion Implant Scheduling Eval

Hidden evaluator and reference oracle for `semiconductor_ion_implant_scheduling`.

The evaluator parses `solution.json`, reconstructs route precedence, machine qualification, processing duration, setup gaps, maintenance, reticle availability, operator calendars, implanter chamber clean resets, machine-specific latest-start windows, furnace batch compatibility, family commitments, and FOUP buffer capacity. It reports feasibility plus a minimization objective.

# Steel SCC Ladle-Energy Reschedule Eval

Hidden evaluator for the Harbor task `steel_scc_ladle_energy_reschedule`.

The checker reads the public operating tables, validates a scenario-indexed
steelmaking-continuous casting schedule, reconstructs process durations,
machine setups, cast continuity, ladle circulation, crane buckets, secondary
crew/lab buckets, ladle preheat buckets, and oxygen/energy score components.
The reference oracle is a deterministic dispatch-repair heuristic designed to
produce a feasible incumbent within the five-minute benchmark budget.

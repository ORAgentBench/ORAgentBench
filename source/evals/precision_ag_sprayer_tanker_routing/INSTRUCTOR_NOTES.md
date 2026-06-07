# Instructor Notes

This task is intended to test expert-level routing/synchronization modeling rather than ordinary sequencing. Strong submissions should either use a compact synchronized routing formulation with a good incumbent or a heuristic/matheuristic that reasons about field clusters, tank inventory, refill/rinse timing, weather windows, pad congestion, and tender availability.

Blocking failure modes:

- spraying a field outside its hard window,
- ignoring sprayer tank inventory or mix residue changes,
- submitting unmatched sprayer/tender rendezvous events,
- reloading tenders at pads instead of the depot,
- treating the tender as infinite-capacity or mix-agnostic,
- spraying outside the zone/mix weather windows,
- overlapping pad service or using a pad during a blackout interval,
- missing the sensitive spacing or cluster elapsed-time rules.

The public data are synthetic but structured from the 2024 sprayer/tender synchronized vehicle-routing paper and augmented with realistic precision-agriculture operating rules.

# Instructor Notes

This task is intended to sit in the L3-L4 medium band. The seed is a bottleneck
bandwidth path through a required service node. The hard variant adds a
realistic multi-service protection layer: each enterprise service has its own
primary and backup path, latency and bottleneck floors, a backup reservation
fraction, and a weighted primary bottleneck contribution. The main difficulty
increase is the shared link-capacity reservation across all services, which
couples route choices that would otherwise decompose by service. The final
hardening layer adds N-1 shared-risk failover: for every single risk group
outage, affected services switch to backup while unaffected services remain on
primary, and committed active traffic must fit on surviving links.

The public prompt discloses every rule checked by the evaluator. Hidden files
should not be copied into public Harbor app files.

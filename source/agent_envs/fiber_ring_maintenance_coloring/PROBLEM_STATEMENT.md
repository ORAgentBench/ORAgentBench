# Fiber Ring Maintenance Coloring

A telecom network operations center must schedule all planned fiber-span maintenance jobs into a short set of weekend outage windows. Each span has a district, labor need, splice-rig need, critical-service flag, and customer-impact rate. Every span must be assigned to exactly one eligible window.

The plan should minimize total operating and customer-impact cost. Costs include traffic-sensitive impact for the assigned window, extra access costs listed for eligible span-window pairs, opening a maintenance window, mobilizing each district in a used window, and fragmentation penalties when a district's work is spread across too many windows.

The schedule must respect maintenance-window labor and rig capacities, critical-span limits, district crew limits, shared-conduit conflicts, customer service-group redundancy limits, ring-continuity cutset limits, district recovery limits across adjacent outage windows, pair-specific restoration separation rules, and the listed preparation-before-cutover ordering rules.

## Data

- `config.json`: global tolerance and planning metadata.
- `windows.csv`: outage windows, chronological order, capacities, traffic multipliers, and activation cost.
- `links.csv`: fiber spans to maintain, endpoint labels, district, resource needs, critical flag, and base customer-impact rate.
- `eligible_windows.csv`: span-window pairs that the operations team has approved, with extra access cost.
- `districts.csv`: district mobilization cost, local capacity, and fragmentation penalty.
- `conflict_pairs.csv`: pairs of spans that cannot be down in the same window.
- `service_groups.csv` and `service_group_links.csv`: customer-facing route groups and their per-window redundancy limits.
- `continuity_cutsets.csv`: network cutsets whose listed spans cannot be taken down together beyond the stated limit in any single window.
- `precedence.csv`: preparation or testing jobs that must be scheduled before dependent cutovers.
- `district_recovery_rules.csv`: adjacent-window recovery limits for districts that share rollback crews across overnight or high-risk cutovers.
- `recovery_pair_rules.csv`: pair-specific minimum separation between critical restoration domains that cannot be cut and tested in adjacent outage windows.
- `specialist_requirements.csv` and `specialist_capacity.csv`: scarce OTDR, traffic-escort, and customer-liaison specialist hours consumed by particular spans in each outage window.
- `rolling_service_limits.csv`: rolling multi-window customer-service limits that prevent a service group from concentrating too many outages across a recovery block.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `link_id,window_id`. Include exactly one row for every link in `links.csv`. The evaluator also checks specialist-hour capacities and rolling service-group outage blocks from the public rule tables.

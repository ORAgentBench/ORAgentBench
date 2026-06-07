# Fiber Ring Maintenance Coloring

A telecom network operations center is preparing a weekend maintenance program for a metro fiber ring. The work consists of planned fiber-span outages across several districts, from Friday night through early Sunday morning. Each span has field crew needs, splice-rig needs, customer-impact exposure, district ownership, and sometimes critical-service sensitivity. The operations team has already identified which outage windows are practical for each span.

The schedule should assign every maintenance span to one approved outage window. A good program keeps field work within the weekend maintenance capacity, avoids concentrating outages that would weaken ring continuity or customer redundancy, and balances lower-traffic outage windows against activation, access, district mobilization, and fragmentation costs. Some spans are preparatory or testing work that should happen before dependent cutovers, and some restoration domains need enough separation between outage windows for rollback and verification.

## Submission Format

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
link_id,window_id
```

Include one row for every `link_id` in `links.csv`, assigning it to one of its approved windows from `eligible_windows.csv`. The submitted window identifiers should come from `windows.csv`.

## Data Packet

- `config.json`: planning metadata and numerical tolerance.
- `windows.csv`: outage windows in chronological order, with weekend labels, crew and rig capacity, critical-span operating context, traffic multiplier, and window activation cost.
- `links.csv`: fiber spans, endpoint labels, district ownership, outage duration, crew and rig effort, critical-service flag, and base customer-impact rate.
- `eligible_windows.csv`: span-window combinations already cleared by operations, plus any extra access cost for using that window.
- `districts.csv`: district mobilization cost, local work limits, preferred spread of work across windows, and fragmentation penalty context.
- `conflict_pairs.csv`: span pairs that share conduits, access points, or restoration exposure and should not be down together.
- `service_groups.csv` and `service_group_links.csv`: customer-facing route groups whose diverse paths should remain available during each outage window.
- `continuity_cutsets.csv`: ring-continuity groups where too many simultaneous outages would put a major route at risk.
- `precedence.csv`: preparation, testing, or isolation work that needs to occur before a dependent cutover.
- `district_recovery_rules.csv`: adjacent-window recovery considerations for districts sharing rollback crews or high-risk restoration coverage.
- `recovery_pair_rules.csv`: pair-specific restoration domains that need separation between outage windows.
- `specialist_requirements.csv` and `specialist_capacity.csv`: scarce specialist hours, such as OTDR, traffic escort, or customer liaison support.
- `rolling_service_limits.csv`: multi-window service-protection blocks that prevent a customer group from absorbing too dense a sequence of outages.

## Operating Intent

Think of the weekend as a compact outage-coloring program: every span needs a color-like outage window, but the choice is shaped by crew capacity, specialist availability, customer exposure, ring topology, and recovery practicality. Lower-traffic windows reduce customer-impact cost, yet opening windows, mobilizing district teams, and scattering a district across too many windows also carry cost.

The public data describe all approved placements and operational safeguards. Use them to produce a feasible schedule that assigns all spans, keeps the ring and service groups recoverable across the weekend, respects preparation-before-cutover timing, and avoids overloading shared district and specialist resources. The objective is to minimize the total maintenance and customer-impact cost implied by the chosen outage windows.

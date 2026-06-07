# Instructor Notes

This task is intended as a top-end medium network-flow benchmark, near the L3
to L4 boundary.

Paper/source basis:

- 2023 Sustainability paper on sustainable reverse logistics network design
  for waste electric-vehicle batteries with multiple battery kinds and
  multiple recovery technologies.
- The benchmark keeps the multi-echelon reverse-logistics structure but uses
  synthetic, self-contained data.

Why this is not a toy flow problem:

- Facility opening decisions interact with capacities and minimum utilization.
- Source-market identity must be preserved through transshipment because audit
  and damaged-pack rules depend on market attributes.
- Chemistry-specific policy shares couple all downstream choices.
- Carbon accounting is a hard global cap and is intentionally tight in the
  reference solution.
- Lane capacities and NMC/hazmat eligibility make cheap paths unavailable for
  some flows.

Expected modeling approach:

- A direct MILP with binary facility decisions and continuous multi-commodity
  flows should solve inside the benchmark budget.
- The instance should not require decomposition or heuristics, which keeps it
  in the medium band, but weak or aggregated formulations can easily miss
  traceability and damaged-pack rules.

Future hardening ideas:

- Add a two-period return forecast with carryover inventory at hubs.
- Add inspection yield uncertainty or scenario-weighted outlet capacity.
- Add truck tour consolidation or per-mode departure batches.
- Add battery-state-of-health grades as a third commodity dimension.
- Add regulatory regional take-back quotas that bind by province.

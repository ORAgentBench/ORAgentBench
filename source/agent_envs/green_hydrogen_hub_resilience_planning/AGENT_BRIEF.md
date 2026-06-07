# Agent Brief: Green Hydrogen Hub Resilience Planning

You are helping a regional clean-energy authority prepare a one-day operating
and resilience plan for a network of green hydrogen production hubs. The
network serves transit depots, critical backup-power customers, port drayage,
an industrial pilot, and airport ground equipment. Renewable power, demand,
water permits, module derates, and road capacity all vary across the supplied
stress scenarios.

This benchmark tests whether you can build a scenario-aware optimization model
or a carefully validated hybrid method from public planning data. The first
stage is the common infrastructure posture: which production sites are active,
how many electrolyzer modules and tank modules are available, and which sites
carry high-purity polishing capability. Scenario policies then decide hourly
module operation, production, grid and renewable power use, storage, truck
deliveries, and any shortage.

Use `PySCIPOpt` in the benchmark environment when you build a MIP. Set SCIP's
relative gap target to `0.0005`. A full deterministic-equivalent model has
integer module states, truck-trip counts, inventory recursions, scenario risk,
and service-floor logic, so a plain monolithic model may struggle under the
five-minute solve budget. Aim for a feasible policy first, then improve it with
decomposition by scenario, rolling-horizon repair, warm starts, local search,
or a smaller master-and-repair model if that is faster. Submit the best
feasible policy you can validate.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/sites.csv`
- `data/customers.csv`
- `data/lanes.csv`
- `data/scenarios.csv`
- `data/hourly_forecast.csv`
- `data/base_customer_hourly_demand.csv`
- `data/scenario_site_hourly.csv`
- `data/scenario_customer_hourly_demand.csv`
- `data/scenario_lane_hourly.csv`

The hidden evaluator is not mounted inside this public agent environment.
Build your own checks from the data files and record the checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language mathematical model or algorithm description.
- `solve.py`: the script used to create the submitted policy.
- `solution.json`: the infrastructure and scenario policy.
- `solve_log.md`: commands run, solver status, objective or score if known, and
  validation notes.

The top-level `solution.json` object must contain:

```json
{
  "infrastructure": [],
  "operations": [],
  "deliveries": [],
  "shortfalls": []
}
```

Use one `infrastructure` row for every production site. Use one `operations`
row for every scenario, hour, and site. Use one `shortfalls` row for every
scenario, hour, and customer. `deliveries` may be sparse, but every delivery
row must reference a known lane and include both delivered kilograms and truck
trip count.

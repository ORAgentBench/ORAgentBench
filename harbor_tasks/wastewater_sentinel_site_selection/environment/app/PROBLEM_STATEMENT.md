# Wastewater Sentinel Site Selection

A city public-health laboratory is expanding its wastewater sentinel network for respiratory, enteric, opioid-marker, and antimicrobial-resistance surveillance. The lab must choose sampling sites before knowing which outbreak scenario will matter next week. Each selected site uses one sampler method and a weekly sample count. The selected network should cover high-risk neighborhoods across scenarios while staying within budget, laboratory throughput, and field crew limits.

You are helping a city public-health laboratory choose a weekly wastewater sentinel monitoring network. The same selected sampling sites, sampler methods, and weekly sample counts must work across several plausible outbreak scenarios with different pathogen targets, sewershed signal decay, and neighborhood risk patterns.

The goal is to maximize expected public-health detection value with an additional reward for a strong worst-scenario coverage floor, net of deployment and weekly operating costs.

## Data

- `candidate_sites.csv`: candidate manhole, trunk, interceptor, plant, and campus sampling locations, including district, trunk group, access cost, sampler eligibility, sample-count bounds, and access flags.
- `sampler_methods.csv`: sampler deployment cost, per-sample cost, lab hours, field hours, and detection multiplier.
- `tracts.csv`: neighborhood tracts, population, borough, district, vulnerability flag, and priority-facility flag.
- `site_tract_coverage.csv`: sparse coverage links from candidate sites to tracts, including catchment fraction, travel time, dilution factor, and whether the site can directly reach a priority facility tract.
- `scenarios.csv`: outbreak scenario probabilities, pathogen type, signal and decay multipliers, vulnerability weighting, and facility-alert flag.
- `scenario_tract_risk.csv`: scenario-specific tract risk points and detection thresholds.
- `adjacency_conflicts.csv`: pairs of sites that cannot both be selected because they are redundant adjacent trunk segments or use the same safe-access pullout.
- `trunk_group_caps.csv`: maximum selected sites per trunk group.
- `district_caps.csv`: district-level weekly field-hour and selected-site limits.
- `config.json`: citywide budget, lab, field, sample, sampler-count, equity, and robust-floor settings.

## Operating Rules

Each selected site must use exactly one allowed sampler method and an integer weekly sample count within the site's bounds. Unselected sites should not appear in the final plan.

The plan must respect the total deployment and weekly operating budget, total laboratory hours, total field hours, total weekly sample count, composite-site limit, passive-site limit, and minimum/maximum selected-site counts.

District caps limit both the field hours and the number of selected sites assigned to each district. Trunk group caps limit redundant selections in the same sewer trunk group. Site pairs listed in `adjacency_conflicts.csv` cannot both be selected.

For each scenario and tract, detection coverage depends on selected sites that cover that tract, their weekly sample counts, sampler method detection multiplier, the site-to-tract coverage fraction, dilution factor, and scenario signal/decay multipliers. A tract is considered covered in a scenario only when the accumulated detection signal meets that tract's scenario threshold.

In every scenario, high-vulnerability tracts must receive at least the configured share of their total risk points covered. For scenarios marked as facility-alert, at least one selected composite-sampler site must directly reach a priority-facility tract.

## Submission Schema

Write `submissions/solution.csv` with exactly these columns:

```csv
site_id,sampler,weekly_samples
```

Include one row for each selected site. `sampler` must be one of the sampler methods in `sampler_methods.csv`, and `weekly_samples` must be a nonnegative integer. Do not include duplicate site rows. Zero-sample rows are ignored but still checked for valid IDs and sampler names.

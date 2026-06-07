# Clinical Trial Site Portfolio Selection

A clinical trial sponsor is selecting global sites for a study with an eight-month enrollment window. Each selected site is activated at one tier: core, enhanced recruitment, decentralized-plus, or cold-chain specialty. The selected portfolio must be chosen before actual disease prevalence, startup delays, dropout pressure, and screen-failure rates are known.

The goal is to maximize expected cohort enrollment coverage plus a reward for the weakest scenario's enrollment coverage, net of startup and monthly operating costs.

You are helping a sponsor and CRO choose a global site portfolio for an eight-month enrollment window. The same selected sites and activation tiers must perform well across uncertain recruitment scenarios with different disease prevalence, startup delay, dropout, and screening-failure conditions.

## Data

- `sites.csv`: candidate sites with region, country, site type, startup and monthly costs, startup days, coordinator capacity, quality and diversity scores, operational readiness, and enrollment/screening caps.
- `activation_tiers.csv`: tier-specific cost, enrollment, monitoring, tele-visit, and cold-chain requirements.
- `cohorts.csv`: trial cohorts by indication and demographic group, with value, enrollment target, and equity coverage requirement.
- `site_cohort_enrollment.csv`: sparse links describing which cohorts each site can recruit and the base monthly enrollment and screening yield.
- `scenarios.csv`: scenario probabilities and multipliers for disease prevalence, startup delay, dropout, and screen-failure pressure.
- `country_caps.csv`: minimum and maximum selected sites by country.
- `region_rules.csv`: regional site-count, diverse-site, and monitoring-hour rules.
- `site_conflicts.csv`: site pairs that cannot both be selected because of shared investigators, referral base, or competing network assumptions.
- `config.json`: global budget, staffing, monitoring, quality, cold-chain, and site-count settings.

## Operating Rules

Each selected site must use exactly one eligible activation tier. Unselected sites should not appear in the final plan.

The portfolio must respect startup budget, monthly budget, coordinator-FTE budget, total monitoring-hour budget, minimum and maximum selected-site counts, minimum average site quality, minimum cold-chain-ready site count, and maximum inexperienced-site count.

Activation tiers have eligibility requirements. A decentralized-plus site requires tele-visit readiness. A cold-chain specialty site requires cold-chain readiness. Tier-level maximum counts also apply.

Country caps limit selected sites within each country. Region rules impose minimum and maximum site counts, minimum diverse-site counts, and monitoring-hour caps. Site pairs listed in `site_conflicts.csv` cannot both be selected.

For each scenario and cohort, expected recruited patients depend on selected sites linked to that cohort, the selected activation tier, enrollment months, site startup delay, disease prevalence, dropout, screen-failure pressure, and diversity factor. A cohort is counted as covered in a scenario only when expected recruited patients meet its scenario-adjusted target.

Cohorts with a positive `equity_min_rate` must achieve at least that share of their weighted value covered in every scenario. The final score also rewards the weakest scenario's covered cohort value.

## Submission Schema

Write `submissions/solution.csv` with exactly these columns:

```csv
site_id,tier
```

Include one row for each selected site. `tier` must be one of the tiers in `activation_tiers.csv`, and it must satisfy the site's readiness requirements. Do not include duplicate site rows.

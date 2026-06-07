# Agent Brief

Plan a private 5G small-cell deployment for a compact city district. Read `/app/data`, write a mathematical model, implement a PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and `solution.csv` under `/app/submissions`.


# Private 5G Small-Cell Planning

A city economic-development office is funding a private 5G pilot for industrial blocks, clinics, transit nodes, and mixed-use neighborhoods. Candidate small-cell sites have different build costs, operating costs, throughput limits, backhaul readiness, and practical limits on how many zones they can serve. Demand zones have residential demand, enterprise-device demand, critical-facility flags, and minimum radio-quality expectations.

Choose which sites to activate and which zones to serve. The plan should maximize covered service value net of recurring operating burden while staying within the deployment budget. A zone may be assigned only to a listed feasible site, and assigned demand consumes that site's throughput. Critical-facility zones need a high aggregate coverage share, and the deployed network must include enough fiber-ready sites for resilient backhaul.

## Data

- `config.json`: planning budget, critical-zone service floor, minimum fiber-ready site count, and evaluation tolerances.
- `candidate_sites.csv`: candidate site attributes, including cost, operating burden, throughput, backhaul readiness, and zone-count limit.
- `demand_zones.csv`: demand-zone attributes, priority flags, demand scale, and value weights.
- `coverage_options.csv`: feasible site-zone radio links with signal score, demand load, and expected latency.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,site_id,zone_id,value`.

Use `build` rows to mark activated sites with value 1. Use `cover` rows to assign a zone to one activated site with value 1. Omit zero-valued rows.

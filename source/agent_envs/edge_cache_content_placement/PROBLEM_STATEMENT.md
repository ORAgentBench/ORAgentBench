# Edge Cache Content Placement

A retail media and streaming platform is deciding which content objects to cache at edge sites for the next planning window. Demand can be served from an eligible edge site only if the content is cached there; otherwise it falls back to origin/backhaul. The plan should minimize storage, serving, latency, and origin fallback cost while respecting cache capacity, origin-fetch limits, sparse demand-site eligibility, and minimum edge-service rates.

## Data

- `edge_sites.csv`: edge region, cache capacity, storage cost, origin-fetch limit, and maximum freshness tier supported by the site.
- `contents.csv`: content category, object size, freshness tier, and origin cost.
- `demand.csv`: region-content demand, minimum edge-service rate, and latency weight.
- `demand_site_eligibility.csv`: feasible demand-site pairs with latency and serving cost.

## Submission Schema

Content can be cached only at sites whose supported freshness tier is high enough for that content.

Write `/app/submissions/solution.csv` with columns `row_type,site_id,content_id,demand_id,value`. Use `cache`, `serve`, and `origin` rows.

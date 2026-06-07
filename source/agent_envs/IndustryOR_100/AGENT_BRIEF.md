# Agent Brief: GlobalNet Multi-Service Protected Routing

You are an optimization agent helping GlobalNet provision multiple protected
communication services from `A` to `E` through required packet-inspection
service node `C`.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- directed nodes and links,
- service-specific primary and backup path-selection decisions,
- path continuity from each service origin to its destination,
- required passage through each service's service node,
- bottleneck bandwidth for every service/path pair,
- service-specific latency limits and bandwidth floors,
- primary/backup link eligibility,
- same-service link disjointness and shared-risk group disjointness,
- shared link-capacity reservation across all services,
- single shared-risk-group outage failover capacity,
- provider exclusion on any service that names one,
- the objective of maximizing the weighted primary bottleneck score.

Use `PySCIPOpt` in the task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the bandwidth path problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `100`, the twentieth Hard instance. The
seed asks for a loop-free path from `A` to `E` through `C` that maximizes the
minimum link bandwidth.

This hard variant keeps that core and expands it into a realistic telecom
multi-service routing task with:

- ten directed network nodes,
- thirty directed links,
- two enterprise services, each with a primary path and a warm backup path,
- service-specific latency ceilings and bottleneck floors,
- fixed committed bandwidth and fractional backup reservations,
- link-level primary/backup eligibility,
- same-service link-disjoint protection,
- same-service shared-risk group disjointness so a single conduit cut cannot
  take out both paths of one service,
- a premium-service carrier policy,
- shared reservation capacity on every directed link,
- N-1 shared-risk failover capacity where affected services activate backup and
  unaffected services stay on primary.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/nodes.csv`
- `data/links.csv`
- `data/service_demands.csv`
- `data/service_policy.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
service_id,path_type,sequence,link_id
TRADE_FEED,primary,1,L17
OPS_MONITOR,backup,1,L19
```

## Success Criteria

- Every service has exactly one continuous primary path and one continuous
  backup path.
- Every path passes through its required service node.
- No service/path repeats a node.
- Primary and backup use only links eligible for that path type.
- Primary and backup of the same service are link-disjoint and
  shared-risk-group disjoint.
- Service-specific latency limits and bandwidth floors are respected.
- Any service-specific primary-carrier policy is respected.
- Shared capacity reservations fit on every directed link.
- Every single-risk-group outage state fits committed active traffic on the
  surviving links.
- The weighted primary bottleneck score should be as large as possible.

Spectrum-slot realism: each submitted path row must include `slot_id`. The same path must keep one continuous slot across every link, primary and backup for a service must use different slots, and `link_slot_availability.csv` publishes which slots are usable on each link. Regenerator sites are listed in `regenerator_sites.csv` for operational context.

# Multi-Service Protected Bandwidth Routing
You are an optimization agent helping GlobalNet provision multiple protected
communication services from `A` to `E` through required packet-inspection
service node `C`.

GlobalNet is provisioning protected enterprise communication services over a
shared metro backbone. Each service enters at node `A`, must pass through the
packet-inspection service node listed for that service, and must leave at node
`E`. The operations team needs a high-bandwidth primary service chain plus a
warm backup service chain for every service.

The planning objective is to maximize the weighted primary-path bottleneck score
while respecting the service, protection, carrier-policy, and shared reservation
rules in the public data. The plan must also remain operational after any one
published shared-risk group is lost.

## Public Data

- `config.json` gives the origin, required service node, destination, normal
  reservation utilization limit, outage utilization limit, and disjointness
  settings.
- `nodes.csv` lists network nodes, node types, regions, and operational notes.
- `links.csv` lists directed communication links with bandwidth, latency,
  provider, shared-risk group, primary eligibility, and backup eligibility.
- `service_demands.csv` lists the services to route, their committed bandwidth,
  backup reservation fractions, objective weights, latency ceilings, bandwidth
  floors, and any primary-carrier policy.
- `service_policy.csv` summarizes the operational rules in table form.
- `spectrum_slots.csv` lists the protected transport slots available for path
  assignment.
- `link_slot_availability.csv` identifies which slots can be used on each link.
- `regenerator_sites.csv` lists sites that can support optical regeneration for
  operational context.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Create `submissions/solution.csv` with the exact schema:

```csv
service_id,path_type,sequence,link_id,slot_id
TRADE_FEED,primary,1,L17,S_GOLD
OPS_MONITOR,backup,1,L19,S_BLUE
```

Use `path_type = primary` for each active service chain and `path_type = backup`
for each warm standby chain. Sequence values must be contiguous positive
integers inside each `(service_id, path_type)` pair.

## Feasibility Rules

- Every listed service must have one primary path and one backup path.
- Each path must start at the service origin, end at the service destination,
  and be a continuous directed path.
- Each path must visit the service node listed for that service.
- Paths must be simple: no repeated nodes within the same service/path pair.
- Primary rows may only use links allowed for primary service. Backup rows may
  only use links allowed for backup service.
- The primary and backup paths of the same service may not share a directed
  link.
- The primary and backup paths of the same service may not use links with the
  same nonempty shared-risk group.
- The primary and backup latency ceilings and bottleneck floors are
  service-specific.
- If a service names a carrier that is prohibited for its primary traffic, its
  primary path may not use links from that carrier.
- Shared link capacity is reserved across all services. A primary path consumes
  the service's committed bandwidth on each used link. A backup path consumes
  the service's committed bandwidth multiplied by its backup reservation
  fraction. The total reserved bandwidth on a link must fit within the published
  utilization limit times that link's capacity.
- The network must pass a single shared-risk-group outage test. For each
  nonempty risk group in `links.csv`, assume all links in that group are down.
  A service whose primary path uses the failed group must switch to its backup
  path; every other service remains on its primary path. The active committed
  traffic in that outage state must use only surviving links and must fit within
  the outage utilization limit times each surviving link's capacity.
- The objective value is the sum of each service's objective weight multiplied
  by that service's primary-path bottleneck bandwidth.

Each path must use one continuous protected transport slot across all of its
links, and a service's primary and backup paths must use different slots. A
slot may be assigned only where the published link-slot availability permits
it. Include the selected slot in every submitted path row.

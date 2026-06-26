# Agent Brief: Low-Stress Cycling Network Design

You are an optimization modeling agent working for a city transportation team.
Your task is to inspect the local files, understand the planning rules, build a
mathematical optimization model, solve the provided instance, and submit an
infrastructure plan.

# Problem Statement

## Background

The city has a directed cycling network. Low-stress links are already usable.
High-stress links become usable only if their edge-upgrade projects are
selected, and upgraded high-stress links touching high-stress nodes must also
satisfy the node passability rule.

Residents choose shortest usable low-stress routes. The city values access to
jobs/services using a piecewise-linear travel-time impedance function, not a
simple binary time threshold. The project portfolio must also satisfy multiple
planning side constraints: edge budget, node budget, capital budget, project
count, downtown disruption limit, equity capital share, project dependencies,
bridge feeder rules, and corridor delivery commitments.

## Business Goal
The city wants to select a portfolio of cycling infrastructure projects that
improves access to jobs and services by usable low-stress bicycle routes.

A project portfolio determines which high-stress links and high-stress nodes can
be used in the bicycle network. Once the selected projects are applied,
residents are assumed to choose the shortest usable low-stress route for each
origin-destination pair.

Each OD pair contributes value according to three factors:

- the number of residents represented by the origin,
- the number of jobs or services represented by the destination,
- the accessibility value of the shortest usable bicycle travel time.

Accessibility is not treated as a simple yes-or-no threshold. Instead, it
declines gradually as travel time increases. Short trips receive the highest
accessibility value, medium-length trips receive reduced value, and trips beyond
the maximum useful travel-time threshold receive no accessibility value. If no
usable route exists for an OD pair, that OD pair also contributes no value.

The total benefit of a project portfolio is the weighted sum of accessibility
contributions across all OD pairs in `data/od_pairs.csv`.

The plan must also be evaluated under resilience scenarios. Each scenario removes
specified corridors or facility types before shortest paths are recomputed. This
means the selected project portfolio should not only perform well under normal
conditions, but should also preserve useful low-stress access when credible
maintenance closures or incident-related disruptions occur.

The optimization objective is to maximize the scenario-weighted total
accessibility benefit while satisfying all project budget, dependency, equity,
disruption, and corridor-commitment requirements.

## Network Usability Rules

The network contains directed edges. A path may use an edge only if that edge is
usable under the selected projects.

1. Low-stress edges are always usable.

2. A high-stress edge is usable only if the corresponding link-upgrade project
   for that edge is selected.

3. Low-stress edges remain usable even if they touch a high-stress node. The
   node rules below only restrict upgraded high-stress edges.

4. When a path uses an upgraded high-stress edge incident to a high-stress node,
   that node must be passable. A high-stress node is passable if either:

- its own protected-intersection or node-treatment project is selected, or
- all high-stress edge-upgrade projects incident to that node are selected.

The second case is an exception used by planners for fully rebuilt junctions:
if every high-stress approach to a junction is upgraded, the individual
protected-intersection treatment is no longer mandatory for routing.


## Planning Constraints

A valid investment plan must choose only projects that are available in the
candidate project set. The plan may include both link-upgrade projects and
node-treatment projects, but every selected project must be part of the defined
planning portfolio.

The selected portfolio must remain within the available implementation resources.
This includes separate limits for linear cycling-link upgrades and intersection
or node treatments, as well as an overall capital budget for the full program.

The plan must also respect practical delivery limits. The total number of
selected projects cannot exceed the maximum number the city is willing to manage
in this planning cycle. In addition, projects that create construction
disruption in sensitive areas, such as downtown, are limited so that the
portfolio remains deliverable and politically acceptable.

Equity requirements must be satisfied whenever the city selects any projects.
If the portfolio is nonempty, a sufficient share of the selected capital
investment must be allocated to projects that serve equity-priority areas or
equity-priority travel needs.

Project dependency rules must be enforced. If one selected project relies on
another project to be useful, safe, or constructible, then the supporting project
must also be included in the portfolio.

Bridge and underpass connector projects need usable approaches on both sides.
When the portfolio selects one of these barrier-crossing projects, each landing
side must include enough eligible feeder or node-treatment projects to make the
connector function as part of the low-stress network.

The plan must also honor corridor delivery commitments. For corridors with
visible buildout requirements, the selected portfolio must include enough
projects from those corridors to meet the required minimum level of investment
or continuity.

Finally, the selected network must be evaluated under resilience scenarios.
Under each scenario, specified corridors or facility types are treated as
unavailable before shortest usable cycling routes are recomputed. The portfolio's
accessibility benefit is then weighted by the importance of that scenario. As a
result, the chosen projects should provide value not only under normal operating
conditions, but also when plausible closures, maintenance events, or disruptions
affect parts of the network.

## Data Dictionary

`data/config.json`

- `edge_budget_km_equivalent`: budget for edge-upgrade projects.
- `node_budget_km_equivalent`: budget for node-treatment projects.
- `capex_budget_mcad`: total capital budget in millions of CAD.
- `max_total_projects`: maximum number of selected projects.
- `max_downtown_disruption_projects`: limit on downtown construction packages.
- `min_equity_capex_fraction`: minimum equity-priority capital share.
- `impedance`: breakpoints and slopes for accessibility decay.

`data/nodes.csv`

- `node_id`: unique node identifier.
- `name`: human-readable node label.
- `x_coord`, `y_coord`: coordinates in the stylized planning grid.
- `planning_area`: broad area label.
- `zone`: finer zone label used by OD data.
- `node_type`: residential, employment, mixed, or service.
- `equity_priority`: whether the node is in or serves an equity-priority area.
- `base_node_stress`: `low` or `high`.
- `node_project_id`: node-treatment project that makes a high-stress node
  passable for upgraded high-stress edges.

`data/edges.csv`

- `edge_id`: unique directed edge identifier.
- `from_node`, `to_node`: directed endpoints.
- `travel_time_min`: cycling time in minutes.
- `distance_km`: physical distance.
- `base_edge_stress`: `low` or `high`.
- `required_project_id`: edge-upgrade project required for a high-stress edge.
- `corridor_id`: corridor or barrier-crossing label.
- `facility_type`: local street, arterial, bridge, or underpass.

`data/projects.csv`

- `project_id`: selectable infrastructure project.
- `name`: project description.
- `project_type`: `edge_upgrade` or `node_treatment`.
- `cost_km_equivalent`: lane-km-equivalent planning budget consumption.
- `capex_mcad`: capital cost in millions of CAD.
- `planning_area`: area served by the project.
- `corridor_id`: corridor or intersection program label.
- `equity_priority`: whether the project counts toward the equity capital rule.
- `disruption_zone`: zone used by the construction disruption constraint.
- `notes`: additional planning context.

`data/od_pairs.csv`

- `od_id`: unique OD-pair identifier.
- `origin`, `destination`: node IDs.
- `resident_weight`: represented residents at the origin.
- `job_opportunities`: represented jobs/services at the destination.
- `purpose`: commute or services.
- `origin_equity_priority`: whether the OD origin is equity-priority.
- `origin_zone`, `destination_zone`: planning zones.

`data/project_dependencies.csv`

- `project_id`: project that triggers a dependency.
- `requires_project_id`: project that must also be selected.
- `rule_note`: business explanation for the dependency.

`data/bridge_feeder_rules.csv`

- Feeder and node-treatment requirements for bridge or underpass connector landings.

`data/resilience_scenarios.csv`

- `scenario_id`: scenario key.
- `scenario_weight`: relative probability/importance weight.
- `blocked_corridors`: semicolon-separated corridor IDs removed in the scenario.
- `blocked_facility_types`: semicolon-separated facility types removed in the scenario.

`data/corridor_commitments.csv`

- `corridor_id`: corridor package that must have a minimum visible buildout.
- `min_selected_projects`: minimum selected projects from that corridor.
- `reason`: operating explanation.

## Required Output

Create:

- `submissions/model.md`
- `submissions/solution.json`
- `submissions/solve_log.md`

The solution JSON must have this form:

```json
{
  "selected_projects": ["PE_01", "PN_N22"]
}
```

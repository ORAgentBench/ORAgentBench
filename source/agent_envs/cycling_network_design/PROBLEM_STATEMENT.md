# Problem Statement

## Background

The city transportation division is preparing a near-term low-stress cycling
investment program. The setting follows the structure of recent cycling-network
design papers: the city selects infrastructure projects, then residents respond
by choosing shortest feasible low-stress cycling routes between residential
origins and job/service destinations.

The instance is a medium-size stylized planning district with corridors,
barrier crossings, arterial links, and stressful intersections. It is designed
to test whether an optimization agent can translate a realistic natural
language planning brief into a mathematical model. The hard part is not the raw
data size; it is correctly modeling the interaction between project selection,
route feasibility, shortest-path response, accessibility decay, and planning
side constraints.

## Business Goal

Select a set of candidate projects that maximizes weighted access to jobs and
services by low-stress bicycle routes.

For each OD pair \(k\), cyclists use the shortest currently usable route. If no
usable route has positive accessibility value, that OD contributes zero. If the
shortest usable travel time is \(t_k\), the OD contribution is:

\[
\text{resident\_weight}_k \times \text{job\_opportunities}_k \times I(t_k)
\]

where \(I(t)\) is the piecewise-linear impedance function in
`data/config.json`:

\[
I(t)=
\begin{cases}
1 - s_1 t, & 0 \le t \le T_1,\\
1 - s_1 T_1 - s_2(t-T_1), & T_1 < t < T_2,\\
0, & t \ge T_2 \text{ or no usable route exists.}
\end{cases}
\]

The objective is the scenario-weighted sum of OD contributions over all rows in
`data/od_pairs.csv`. Resilience scenarios in `data/resilience_scenarios.csv`
remove listed corridors or facility types before shortest paths are recomputed,
so a selected program must perform well under normal operations and credible
maintenance or incident closures.

## Network Usability Rules

The network contains directed edges. A path may use an edge only if that edge is
usable under the selected projects.

1. Low-stress edges are always usable.

2. A high-stress edge is usable only if its edge-upgrade project
   `required_project_id` is selected.

3. Low-stress edges remain usable even if they touch a high-stress node. The
   node rules below only restrict upgraded high-stress edges.

4. When a path uses an upgraded high-stress edge incident to a high-stress node,
   that node must be passable. A high-stress node is passable if either:

- its own node-treatment project `node_project_id` is selected, or
- all high-stress edge-upgrade projects incident to that node are selected.

The second case is an exception used by planners for fully rebuilt junctions:
if every high-stress approach to a junction is upgraded, the individual
protected-intersection treatment is no longer mandatory for routing.

## Planning Constraints

A valid investment plan must satisfy all of the following.

- Select only project IDs listed in `data/projects.csv`.
- Edge-upgrade budget: total `cost_km_equivalent` for projects with
  `project_type = edge_upgrade` must not exceed
  `edge_budget_km_equivalent`.
- Node-treatment budget: total `cost_km_equivalent` for projects with
  `project_type = node_treatment` must not exceed
  `node_budget_km_equivalent`.
- Capital budget: total `capex_mcad` over all selected projects must not exceed
  `capex_budget_mcad`.
- Project-count limit: the number of selected projects must not exceed
  `max_total_projects`.
- Downtown disruption limit: the number of selected projects with
  `disruption_zone = downtown` must not exceed
  `max_downtown_disruption_projects`.
- Equity capital rule: if any project is selected, then selected projects with
  `equity_priority = 1` must account for at least
  `min_equity_capex_fraction` of total selected `capex_mcad`.
- Project dependencies: every row in `data/project_dependencies.csv` must be
  enforced. If `project_id` is selected, then `requires_project_id` must also be
  selected.
- Corridor commitments: every row in `data/corridor_commitments.csv` must be
  enforced. These include visible buildout commitments for resilience corridors such as the west-central north-south relief route. Count selected projects with the listed `corridor_id`; the count
  must be at least `min_selected_projects`.
- Resilience scenarios: for every row in `data/resilience_scenarios.csv`,
  remove the listed blocked corridors and facility types, recompute shortest
  usable routes, and weight that scenario's OD contributions by
  `scenario_weight`.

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

`data/resilience_scenarios.csv`

- `scenario_id`: scenario key.
- `scenario_weight`: relative probability/importance weight.
- `blocked_corridors`: semicolon-separated corridor IDs removed in the scenario.
- `blocked_facility_types`: semicolon-separated facility types removed in the scenario.

`data/corridor_commitments.csv`

- `corridor_id`: corridor package that must have a minimum visible buildout.
- `min_selected_projects`: minimum selected projects from that corridor.
- `reason`: operating explanation.

## Expected Modeling Work

Before solving, build a mathematical model that explicitly defines:

- project-selection variables,
- route or accessibility variables for OD pairs,
- the objective with the impedance function,
- project budget and planning side constraints,
- shortest-path or path-selection logic under the selected infrastructure,
- high-stress edge and high-stress node passability rules,
- dependency, corridor commitment, and equity constraints.

You may solve the model directly as a MILP, use a path-based reformulation, or
combine optimization with exact shortest-path evaluation, but the final
submitted project set must be feasible under the rules above.

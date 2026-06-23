# Urban Drainage MPC Control

A coastal city operates a combined stormwater and sewer drainage network during an approaching convective storm. The network includes detention basins, gravity gates, pump stations, wastewater treatment routing, and tide-exposed outfalls. Operators must choose short-horizon pump and gate actions that reduce flooding at critical assets while limiting unnecessary starts, energy use, first-flush pollution releases, and excessive reliance on outfalls that may be constrained by high tide.

The planning horizon is divided into discrete 15-minute slots. Several rainfall and tide scenarios are provided. Each scenario has an associated probability and specifies the external inflows, operating availability, treatment capacity, and outfall release conditions that may occur during the horizon.

The policy is partially nonanticipative. Controls in the initial locked prefix must be the same across all scenarios, because these actions must be issued before the storm scenario is resolved. After the locked prefix, controls may depend on the realized scenario.

## Data

The instance is defined by the following input files:

* `config.json`: global instance settings, including the time discretization, horizon length, locked-control prefix, feasibility tolerance, and objective weights.
* `basins.csv`: basin-level information, including storage limits, initial and preferred final storage, district membership, asset class, flood damage exposure, pollution exposure, and indicators for critical assets and combined-sewer areas.
* `controls.csv`: pump and gate information, including source and destination nodes, operating groups, per-slot movement limits, minimum operating levels, ramping limits, energy and movement costs, start costs, start budgets, tide exposure, first-flush sensitivity, and transfer timing.
* `control_groups.csv`: group-level operating restrictions, including simultaneous activity limits and scenario-level start limits.
* `group_duty_limits.csv`: rolling-window movement limits for selected shared resources such as electrical feeders, trunk sewers, and relief channels.
* `district_service.csv`: district-level overflow service targets and multipliers for critical districts.
* `scenarios.csv`: scenario identifiers, probabilities, and descriptions.
* `scenario_inflows.csv`: scenario-dependent basin inflows over the planning horizon.
* `control_availability.csv`: scenario-dependent and time-dependent control availability.
* `outfall_limits.csv`: scenario-dependent and time-dependent release limits for tide-exposed outfalls.
* `treatment_capacity.csv`: scenario-dependent and time-dependent wastewater treatment capacity.
* `energy_tariffs.csv`: time-dependent pump energy prices.

## Policy Format

A submitted policy specifies how much water, in megaliters, each control moves in each slot under each scenario. Missing control-scenario-slot entries are interpreted as zero movement.

For every control and every slot in the locked prefix, the submitted movement must be identical across all scenarios. For slots after the locked prefix, movements may be scenario-specific.

## System Dynamics

At each slot, a basin may contain water carried over from the previous slot, external inflow during the current slot, and transfers that have arrived from earlier control actions. A control may remove water from its source basin only if that water is available in the source basin during the same slot. A submitted policy must never move more water out of a basin than is available at that time.

Transfers sent from one basin to another may have a travel delay. Such water becomes available at the receiving basin only after its specified delay has elapsed. Transfers whose arrival would occur after the end of the planning horizon are not allowed.

After inflows, arrived transfers, and control movements are accounted for, each basin has an end-of-slot storage level. If this level exceeds the basin capacity, the excess is counted as overflow and the stored volume is capped at the basin capacity.

Water routed to the wastewater treatment plant or to an outfall leaves the basin system. Water routed to another basin remains in the system and is subject to the applicable transfer timing.

## Operating Rules

Every submitted control movement must satisfy the control’s available capacity in the corresponding scenario and slot. If a control is unavailable, its movement must be zero.

A positive movement indicates that the control is active in that slot. Whenever a control is active, its movement must be at least its minimum positive operating level. Consecutive movements of the same control must respect the applicable ramping limit.

A start is counted when a control is inactive in the previous slot and active in the current slot. For the first slot of the horizon, the control is treated as inactive before the horizon unless otherwise specified by the data. Each control has a maximum number of starts allowed within each scenario.

Controls may also belong to shared operating groups. A group may limit how many of its controls can be active in the same slot, and it may impose a separate limit on the total number of starts within a scenario.

Some groups are subject to rolling duty limits. For each such group, each scenario, and each listed rolling window, the total volume moved by the group over that window must not exceed the corresponding limit.

Controls routed to the wastewater treatment plant share the available treatment capacity in each scenario and slot. Controls routed to the same outfall share that outfall’s release capacity in each scenario and slot. Tide-exposed controls may also be unavailable or capacity-limited under certain tide conditions.

## Score

The evaluator computes an operating and damage cost for each scenario from the submitted policy. Scenario costs may include:

* basin overflow penalties;
* higher flood damage penalties for basins protecting critical assets;
* pollution penalties for overflow from combined-sewer basins;
* pump energy costs using time-dependent tariffs;
* movement costs and start costs for pumps and gates;
* first-flush penalties for early releases from sensitive controls to outfalls;
* final-storage penalties for ending above preferred storage levels;
* district service penalties when expected overflow exceeds district targets.

The final objective combines expected scenario cost with an additional tail-risk penalty for severe storm outcomes. Lower objective values are better, but feasibility has priority over cost.


## Required Output

Create these artifacts under `submissions/`:

- `model.md`: a plain-language explanation of the drainage control model,
  scenario policy, storage dynamics with transfer delays, operating rules, and
  risk treatment.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the scenario control policy.
- `solve_log.md`: commands run, solver or heuristic status, objective estimate
  if available, and validation checks.

The `solution.csv` file must have exactly these columns:

```csv
scenario_id,slot,control_id,volume_ml
```

Rows with zero volume may be omitted. Nonzero rows must use scenario IDs,
control IDs, and slot numbers from the data.

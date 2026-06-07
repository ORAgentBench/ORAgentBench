# Urban Drainage MPC Control

A coastal city is operating a combined stormwater and sewer drainage network
during an approaching convective storm. Operators can open gravity gates, run
pump stations, and route water to treatment or tide-exposed outfalls. They want
to reduce flooding at critical assets while avoiding unnecessary pump starts,
energy use, first-flush pollution releases, and overreliance on outfalls that
may be blocked by high tide.

You are helping a coastal city operations center choose short-horizon pump and
gate controls during a storm. The public data describe a stylized drainage
network with detention basins, gravity gates, pump stations, treatment capacity,
outfall tide limits, and several rainfall/tide scenarios.


The planning horizon is divided into 15-minute slots. Each rainfall/tide
scenario has a probability, basin inflow forecast, control availability, outfall
release limits, and treatment capacity. The first controls are locked because
the operators must issue them before the scenario is resolved; after those
locked slots, controls may differ by scenario.

## Data

- `config.json` contains the time-step length, number of slots, locked-control
  prefix length, feasibility tolerance, and objective penalty weights.
- `basins.csv` lists each basin, district, asset class, storage capacity,
  initial storage, preferred final storage, flood damage cost, pollution cost,
  and whether the basin protects a critical asset or combined sewer area.
- `controls.csv` lists the pumps and gates. Each control has a source basin, a
  destination node, a staffing group, maximum volume per slot, minimum positive
  run volume, ramp limit, energy use, movement cost, start cost, start budget,
  tide exposure flag, first-flush sensitivity flag, and any travel delay before
  water transferred to another basin arrives.
- `control_groups.csv` limits how many controls in a shared staffing or channel
  group can be active during the same slot and how many group starts are allowed
  in one scenario.
- `group_duty_limits.csv` gives rolling-window volume limits for selected
  electrical feeders, trunk sewers, and relief channels. These limits apply to
  the combined volume moved by all controls in that group over each listed
  window length.
- `district_service.csv` gives district-level expected-overflow targets and
  multipliers used for critical districts.
- `scenarios.csv` gives scenario probabilities and descriptions.
- `scenario_inflows.csv` gives basin inflow by scenario and slot.
- `control_availability.csv` gives scenario- and slot-specific capacity
  multipliers for each control. A multiplier of zero means the control is
  unavailable.
- `outfall_limits.csv` gives the maximum total release to each tide-exposed
  outfall in each scenario and slot.
- `treatment_capacity.csv` gives the total volume that may be routed to the
  wastewater treatment plant in each scenario and slot.
- `energy_tariffs.csv` gives the pump energy price by slot.

## Operating Rules

Submit a scenario plan listing how many megaliters each control moves in each
slot. The evaluator treats omitted rows as zero volume.

Water can only be moved from a basin if that water is already stored there or
arrives as inflow during the same slot. Water transferred into another basin
does not necessarily arrive immediately: use the `travel_delay_slots` column in
`controls.csv` to determine when it becomes available at the receiving basin.
Transfers whose arrival would fall after the planning horizon are not allowed.
If the basin storage after inflow and arrived transfers exceeds capacity, the
excess is counted as overflow and the basin is clipped back to capacity.

Every submitted control volume must respect the control's per-slot capacity
after applying the scenario availability multiplier. Positive pump or gate runs
must also respect the listed minimum positive volume. Consecutive slot volumes
for a control may not change by more than the listed ramp limit. Each control
has a scenario start budget, and each control group has a separate scenario
start budget. Shared control groups also limit how many of their controls may be
active in the same slot. Selected groups have rolling duty limits: in every
scenario, the sum of volumes moved by controls in that group over any listed
rolling window must not exceed the group's limit.

Controls routed to `WWTP` share the listed treatment capacity in each scenario
and slot. Controls routed to an outfall share the listed outfall release limit
in each scenario and slot. Tide-limited controls may have reduced capacity in
some scenarios through the availability table.

For every control and locked slot, the submitted volume must be identical across
all scenarios. Later slots may be scenario-specific.

## Score

The evaluator computes each scenario's operating and damage cost from the
submitted policy. Cost components include:

- flood overflow at each basin, with higher damage weights for critical assets;
- pollution cost for overflow from combined-sewer basins;
- pump energy cost using the slot tariff;
- movement and start costs for pumps and gates;
- first-flush penalties for early releases from sensitive controls to outfalls;
- final-storage penalties for ending above each basin's preferred final level;
- district service penalties when expected overflow exceeds district targets.

The final objective is minimized. It combines expected scenario cost with an
additional tail-risk penalty for the worst storm outcomes. A lower objective is
better, but feasibility comes first.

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

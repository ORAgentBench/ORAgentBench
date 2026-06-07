# Steel SCC Ladle-Energy Reschedule

A steel plant needs a one-day steelmaking-continuous casting schedule for a
mix of automotive, line-pipe, bearing, electrical, and structural heats. The
plant must coordinate converter furnaces, ladle furnaces, vacuum and CAS
refining, continuous casters, ladles, transfer cranes, oxygen supply, and
time-varying electricity prices.

You are supporting a steel plant's short-term control room. The plant must
publish a steelmaking-continuous casting schedule for one operating day and a
scenario-ready recovery plan for common disruptions. Each heat travels through
converter steelmaking, secondary refining, and continuous casting while sharing
ladles, cranes, oxygen supply, and peak-price electricity periods.

The submitted plan must cover every listed disruption scenario. The equipment
and ladle choices are a published commitment and must remain consistent across
scenarios. Start times may change by scenario to recover from slower converter
work, delayed vacuum refining, or tighter oxygen supply. Converter operations
may use oxygen cutback mode when needed; this saves oxygen at the expense of a
longer converter cycle and an operating penalty.


## Planning Goal

Minimize the risk-weighted operating score across scenarios. The score includes
weighted heat tardiness, excessive waiting that causes temperature loss,
electricity cost during processing, oxygen shortage and venting penalties,
oxygen-cutback penalties, and casting continuity penalties.

## Hard Operating Rules

Every heat must be processed through all stages in its route and must be cast
on its assigned caster as part of its listed cast string. A heat cannot skip a
required route stage or use a machine that is not eligible for the heat's grade
family, width, and process stage.

Stages for a heat must occur in route order. Minimum transfer times between
stages are listed in `config.json`. A heat cannot wait too long between the end
of its final refining stage and the start of casting because temperature and
superheat would fall below the operating target.

Each machine handles at most one heat at a time. When two consecutive heats on
the same machine have different grade families, the setup time in
`transition_rules.csv` must fit between the two operations.

Each heat uses one ladle across its route. The ladle must be compatible with
the heat's required ladle family and grade family, have enough capacity, and
avoid maintenance windows. The same ladle cannot serve overlapping heats,
including the post-cast cleanout time.

Within each cast string, casting must follow the listed cast sequence. The gap
between consecutive heats in the same cast string must stay within the cast's
maximum break allowance. The cast string must use the caster listed in
`casts.csv` and `heats.csv`.

Transfer crane load is checked in time buckets. Refining and casting starts
consume the crane minutes listed in `crane_requirements.csv`; the total crane
minutes in a bucket cannot exceed the bucket capacity in
`oxygen_energy_slots.csv`.

The oxygen and energy bucket table is used for operating score calculations.
Oxygen demand is accumulated from BOF and RH operations, adjusted by scenario
and cutback mode. Demand above the bucket supply receives a shortage penalty;
large unused oxygen capacity receives a smaller venting penalty. Processing
energy is costed against the bucket electricity prices.

Secondary-refining support is also checked in time buckets. LF, CAS, RH, and
casting starts consume alloy-crew and laboratory minutes by grade family. These
shared support teams are limited by `secondary_resource_slots.csv`; a schedule
that overloads those teams is not operationally usable even if the machines
themselves are free.

Ladle thermal condition matters. If a ladle sits cold too long before the BOF
tap for its next heat, it consumes preheat burner minutes shortly before that
heat starts. The preheat burner bucket capacity is limited, and the preheat
minutes add operating cost. Choosing ladles and timings without regard to this
thermal state can make an otherwise plausible schedule fail.

## Data Dictionary

`heats.csv` lists the mandatory heats, cast string, cast order, assigned caster,
grade family, width, weight, route, release time, due time, priority, cooling
sensitivity, and required ladle family.

`casts.csv` lists cast-string timing windows, caster assignment, target gap,
maximum break allowance, and tundish family.

`route_steps.csv` lists the process stages and nominal durations, oxygen use,
and power load for each route.

`machines.csv` lists process equipment, stage, width range, eligible grade
families, and first-ready time.

`transition_rules.csv` gives sequence-dependent setup times by stage and grade
family transition.

`ladles.csv` and `ladle_grade_compatibility.csv` describe ladle availability,
capacity, family, cleanout time, maintenance windows, and grade compatibility.

`scenarios.csv`, `scenario_stage_multipliers.csv`, and
`scenario_heat_delays.csv` describe the disruption cases used for recovery
timing and oxygen calculations.

`oxygen_energy_slots.csv` gives time-bucket oxygen supply, crane capacity, and
electricity prices. The `oxygen_supply_tonnes_OXYGEN_TIGHT` column overrides
the normal oxygen supply in that scenario.

`crane_requirements.csv` gives the crane minutes consumed when a heat starts a
refining or casting stage.

`secondary_resource_slots.csv` and `secondary_resource_requirements.csv` give
the bucket capacities and grade-specific secondary support minutes for alloy
handling, lab sampling, and ladle preheat.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: your interpretation of the planning problem and the optimization
  or heuristic method you used.
- `solve.py`: the script used to create the submitted schedule.
- `solution.csv`: the operation schedule.
- `solve_log.md`: commands run, method status, objective or score if available,
  and feasibility checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,heat_id,stage,machine_id,start_min,ladle_id,cast_id,caster_id,oxygen_mode,notes
```

Use one `operation` row for every required heat-stage pair in every scenario.
The `stage` values come from the heat's route in `route_steps.csv`; every heat
has exactly one casting stage. Use `start_min` as an integer minute from the
start of the planning horizon. Use the same `machine_id` and `ladle_id` for a
given heat-stage or heat across all scenarios. The `oxygen_mode` field is
`normal` or `cutback`; cutback may only be used on BOF operations and represents
a slower, oxygen-saving converter mode.

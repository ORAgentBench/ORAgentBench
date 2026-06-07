# Agent Brief: Reliant Controls Mission Reliability Plan

You are an optimization agent helping Reliant Controls choose spare levels for
an industrial control unit. Each component class has a table mapping spare
level to achieved reliability. Because the system is serial, every component
class must work for the whole unit to work.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- component classes and allowed spare levels,
- one selected spare level for each component,
- lookup-based component reliability,
- mission profiles and component derating factors,
- mission-profile system reliability and worst-profile reliability,
- total cost, weight, standby-power, and spare-count limits,
- zone area and weight limits,
- supplier concentration limits,
- safety-critical reliability floors,
- interface balance rules,
- the objective of maximizing the worst mission-profile serial reliability.

Use `PySCIPOpt` in the task environment. A common linear modeling approach is
to use log reliabilities and maximize a lower bound on every mission profile's
log reliability. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the spare-parts reliability allocation problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `99`, the nineteenth Hard instance. The
seed asks how many spares to install for each component type to maximize system
reliability under budget and weight limits.

This hard variant keeps that core and expands it into a realistic industrial
electronics planning task with:

- seven component classes,
- five allowed spare levels per component,
- qualification surcharges for high redundancy,
- zone-level board-area and weight limits,
- supplier concentration limits,
- safety-critical reliability floors,
- interface balance rules between coupled component classes,
- environmental mission profiles with component-specific reliability derating,
- minimum profile reliability requirements and a worst-profile objective.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/components.csv`
- `data/reliability_by_spare_level.csv`
- `data/mission_profiles.csv`
- `data/profile_derating.csv`
- `data/zone_limits.csv`
- `data/supplier_limits.csv`
- `data/interface_balance_rules.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
component_id,spare_level
C01,2
```

## Success Criteria

- Exactly one allowed spare level is chosen for every component.
- All aggregate cost, weight, power, spare-count, zone, and supplier limits are
  respected.
- Safety-critical component reliability floors are met.
- Interface balance rules are respected.
- Every mission profile meets its required minimum reliability.
- The worst mission-profile system reliability should be as high as possible.

Additional operational realism is captured in `qualification_bundles.csv`, `common_cause_groups.csv`, and `maintenance_kits.csv`. High-redundancy component choices may trigger qualification cost and weight, common-cause groups require diversified active redundancy, and maintenance kits impose compatible spare-count bands.

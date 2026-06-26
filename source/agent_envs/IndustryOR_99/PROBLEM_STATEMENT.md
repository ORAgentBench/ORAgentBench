# Mission-Profile Reliability Planning
You are an optimization agent helping Reliant Controls choose spare levels for
an industrial control unit. Each component class has a table mapping spare
level to achieved reliability. Because the system is serial, every component
class must work for the whole unit to work.

Reliant Controls is preparing a rugged industrial control unit for a customer
site where field repairs are expensive. The unit contains several component
classes that must all function for the system to operate. The engineering team
can install cold spares for each component class. More spares generally improve
the reliability of that component class, but the extra parts consume budget,
weight, standby power reserve, and board area.

The planning objective is to maximize the worst operational reliability across
the published mission profiles while satisfying the engineering rules in the
public data. A mission profile applies component-specific derating to the
nominal reliability table, representing high-temperature restart, vibration, or
humid standby conditions.

## Public Data

- `config.json` gives the overall cost, weight, standby-power, and total-spare
  limits.
- `components.csv` lists each component class, supplier, installation zone,
  unit cost, unit weight, unit power, board area, safety-critical flag,
  minimum required reliability, and high-redundancy qualification surcharge.
- `reliability_by_spare_level.csv` gives the reliability achieved by each
  allowed spare level for every component.
- `mission_profiles.csv` lists environmental mission profiles and their
  required minimum system reliability.
- `profile_derating.csv` gives component-level reliability derating factors for
  each mission profile.
- `zone_limits.csv` gives board-area and weight limits by installation zone.
- `supplier_limits.csv` gives supplier concentration limits.
- `interface_balance_rules.csv` lists pairs of component classes whose spare
  levels must stay operationally balanced.
- `qualification_bundles.csv` lists additional qualification work triggered by
  certain higher spare configurations.
- `common_cause_groups.csv` lists redundancy groups that must retain sufficient
  supplier and installation-zone diversity when heavily provisioned.
- `maintenance_kits.csv` lists compatible spare-count bands for field-service
  kits.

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

## Feasibility Rules

- For each component, choose one of the spare configurations published in the
  component reliability table.
- Total spare-parts procurement cost plus any high-redundancy qualification
  surcharge must not exceed the published budget.
- Total spare-parts weight plus any high-redundancy qualification weight must
  not exceed the published weight limit.
- Standby power reserve consumed by installed spares must not exceed the
  published limit.
- Total spare units must not exceed the published total-spare limit.
- Board area and installed spare weight must respect each zone's limits.
- Supplier spare-unit and supplier spend limits must be respected.
- Every safety-critical component must meet its published minimum reliability.
- Interface balance rules must be respected.
- For each mission profile, each selected component reliability is multiplied
  by that profile's derating factor for that component. The product of these
  derated component reliabilities must meet the profile's minimum.
- The objective value is the minimum system reliability across all published
  mission profiles.

The additional qualification, common-cause, and maintenance-kit rules are
binding. High-redundancy choices may require extra qualification cost and
weight. Certain higher spare configurations may require further qualification
cost and weight. Once a common-cause group's active redundancy reaches its
published trigger, the selected components must retain the required supplier
and installation-zone diversity. Each maintenance kit must remain within its
compatible total-spare band.

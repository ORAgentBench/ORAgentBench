# Medical Supply DRO Response

## Planning Goal

Create a pre-season and post-disruption operating policy for critical medical
supplies across suppliers, warehouses, clinics, items, response days, and
weighted disruption scenarios. Before the scenario is known, decide which
warehouses to open, how much starting stock to hold, which suppliers to reserve,
and how much surge capacity to reserve by supplier and item. After each
scenario is realized, decide the day-by-day production, inbound movements to
warehouses, outbound clinic deliveries by fleet, local emergency purchases, and
unmet demand.

The checker first verifies all hard operational rules. Among feasible policies,
lower objective is better. The objective includes first-stage fixed and reserve
costs, expected scenario operating costs, a tail-risk charge, and a
distributional-stress premium that penalizes plans whose scenario costs vary
too sharply under an ambiguity set around the empirical scenario weights.

## Important Modeling Advice

This is a distributionally robust, multi-period recourse task with interacting
network, inventory, production, service, and fleet rules. A plain model with
every possible shipment choice can be difficult inside the benchmark time
limit. It is acceptable to use a filtered set of sensible lanes, construct a
rolling-horizon solution, build a feasible policy heuristically and then repair
or improve it with an optimizer, or use another fast method that produces a
good feasible policy.

## First-Stage Planning Rules

Each warehouse in `data/warehouses.csv` must be marked open or closed. No more
than the configured maximum may be opened, and at least the configured number
of opened warehouses must support cold-chain storage. Closed warehouses cannot
hold stock or ship supplies.

Each supplier in `data/suppliers.csv` must be marked active or inactive. At
least the configured minimum number of suppliers must be active. Reserved
capacity is chosen by supplier and item using
`data/supplier_item_capacity.csv`; incompatible pairs have zero available
capacity. Reserved capacity is paid for before the scenario is known and is
limited by supplier activation, item compatibility, and supplier line-hours.

Initial stock is chosen by warehouse and item. It is paid for before the
scenario is known, consumes storage volume, and cannot exceed the item-specific
warehouse limit. Cold-chain items can be stocked only in cold-chain warehouses.
The activation, starting-stock, and reserved-capacity spend must respect the
planning budget in `data/config.json`.

## Scenario-Period Recourse

Each scenario in `data/scenarios.csv` has a probability and represents one
possible disruption family. Demand is listed in
`data/scenario_period_demands.csv` by scenario, day, clinic, and item. For each
scenario-day-clinic-item combination, delivered quantities, local emergency
purchases, and unmet demand must account for the full demand.

Production is adaptive to the realized scenario. A supplier can produce only
items for which capacity was reserved. Actual day capacity is adjusted by
`data/scenario_period_supplier_availability.csv`. Production also carries
line-start rules from `data/suppliers.csv` and
`data/supplier_item_capacity.csv`: a supplier can run only a limited number of
item lines per day, a positive run must clear the item-specific minimum batch,
and setup hours count against the same disrupted line-hour pool as unit
production. Produced supply must be sent to warehouses over listed
supplier-warehouse lanes and must respect scenario lane capacities in
`data/scenario_period_supplier_lane_impacts.csv`.

Warehouse inventory is tracked separately for each scenario. Starting stock is
available at the beginning of the first day. New inbound receipts may have an
item-specific release lag in `data/items.csv`; the antiviral supply, for
example, must pass cold-chain quality release before it can be dispatched from
the warehouse on a later day. Quarantined receipts still consume warehouse
storage while they wait for release. Warehouse storage and outbound handling
are adjusted by
`data/scenario_period_warehouse_availability.csv`. Oxygen uses returnable
cylinders: a fraction of oxygen delivered from a warehouse returns after the
configured lag and can be shipped again in later days.

Clinic deliveries may use only listed warehouse-clinic lanes in
`data/warehouse_clinic_lanes.csv`. Day-specific road impacts in
`data/scenario_period_road_impacts.csv` adjust lane capacity, travel time, and
extra transport cost. Cold-chain items must use cold-chain-capable fleets.
Badly disrupted road periods may require high-clearance or airlift fleets, and
non-airlift fleets cannot exceed their maximum travel-time limit. Fleet
availability is listed in `data/warehouse_fleet.csv`.

Emergency purchases are allowed but limited by both
`data/scenario_expedite_caps.csv` and each clinic's local purchase fraction.
Unmet demand is allowed but expensive and cannot bypass the service floors.

## Service, Equity, And Receiving Rules

Every clinic has final service floors by item in `data/clinics.csv`. The
cumulative delivered-plus-emergency-purchased amount must meet the appropriate
fraction of those final floors after each day using `data/service_targets.csv`.
Critical clinics cannot be left far behind easier clinics: for each scenario
and item, a critical clinic's final fill rate may not be more than the
configured fairness gap below any non-critical clinic's fill rate.

Each clinic has a daily receiving-capacity limit. Cold-chain emergency purchase
and delivered antiviral quantities also count against the clinic's cold
storage capacity.

## Data Dictionary

`data/config.json` contains the planning budget, warehouse and supplier count
rules, distributional ambiguity radius, tail-risk settings, fairness gap,
oxygen-cylinder return settings, default release-lag settings, and numerical
tolerance.

`data/items.csv` describes item volume, load factor, pre-positioning,
production, capacity-reservation, emergency-purchase, shortage, and holding
costs; cold-chain, returnable-container, and release-lag flags; and
per-warehouse stock limits.

`data/warehouses.csv`, `data/suppliers.csv`, `data/clinics.csv`, and
`data/periods.csv` define the facilities, demand points, and response days.

`data/supplier_item_capacity.csv` lists compatible supplier-item pairs,
maximum reserved capacity, line-hour usage, minimum batch quantity, setup
hours, and setup cost.

`data/supplier_warehouse_lanes.csv` and
`data/warehouse_clinic_lanes.csv` list allowed transport lanes.

`data/scenarios.csv`, `data/scenario_period_demands.csv`,
`data/scenario_period_supplier_availability.csv`,
`data/scenario_period_supplier_lane_impacts.csv`,
`data/scenario_period_warehouse_availability.csv`, and
`data/scenario_period_road_impacts.csv` describe scenario-period uncertainty.

`data/warehouse_fleet.csv`, `data/fleet_types.csv`,
`data/service_targets.csv`, and `data/scenario_expedite_caps.csv` define the
fleet, response-floor, and emergency-purchase rules.

## Submission Format

Submit exactly one CSV at `/app/submissions/solution.csv` with this header:

```csv
row_type,scenario_id,period_id,origin_id,destination_id,clinic_id,item_id,fleet_type,quantity,decision
```

Use the following row types:

- `warehouse`: one row per warehouse. Put the warehouse in `origin_id`, leave
  scenario, period, destination, clinic, item, fleet, and quantity blank, and
  set `decision` to `open` or `closed`.
- `supplier`: one row per supplier. Put the supplier in `origin_id`, leave the
  other ID columns and quantity blank, and set `decision` to `active` or
  `inactive`.
- `stock`: one row per warehouse-item pair. Put the warehouse in `origin_id`,
  the item in `item_id`, the starting stock in `quantity`, and `decision` as
  `stock`.
- `reserve`: one row per supplier-item pair. Put the supplier in `origin_id`,
  the item in `item_id`, the reserved surge capacity in `quantity`, and
  `decision` as `reserve`.
- `produce`: scenario-day production by supplier and item. Put the supplier in
  `origin_id`, the item in `item_id`, the produced quantity in `quantity`, and
  `decision` as `produce`.
- `inbound`: scenario-day movement from supplier to warehouse. Put the supplier
  in `origin_id`, the warehouse in `destination_id`, the item in `item_id`, the
  quantity in `quantity`, and `decision` as `inbound`.
- `dispatch`: scenario-day movement from warehouse to clinic. Put the warehouse
  in `origin_id`, the clinic in `clinic_id`, the item and fleet type in their
  columns, the quantity in `quantity`, and `decision` as `dispatch`.
- `expedite`: one row for every scenario-day-clinic-item combination. Put the
  clinic in `clinic_id`, the item in `item_id`, the local emergency purchase in
  `quantity`, and `decision` as `expedite`.
- `unmet`: one row for every scenario-day-clinic-item combination. Put the
  clinic in `clinic_id`, the item in `item_id`, the unmet quantity in
  `quantity`, and `decision` as `unmet`.

Rows with positive quantities should be reported for `produce`, `inbound`, and
`dispatch`; zero rows are allowed but not required for those row types.

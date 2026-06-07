# Dynamic Cold-Chain Vaccine Replanning

You support a regional vaccine manufacturer and public-health logistics desk.
The organization fills vaccine batches at three sites, moves released product
into cold-chain distribution centers, and serves hospitals, pharmacies, rural
clinics, and a mobile field program over a 10-week planning horizon.

The operating plan must balance production cost, overtime, emergency material
purchasing, freezer storage, cold-chain transportation, service shortfall
penalties, and replanning disruption costs when the environment changes. Plans
should be robust enough for near-term execution, while later event steps must
adapt the currently visible state and approved plan rather than starting from a
fresh greenfield plan.

All quantities in the CSV data are in thousand-dose equivalent units, even when
legacy column names use `tons`.

The plan should represent realistic cold-chain operations. Production can occur
only at feasible plant-product combinations, and positive production requires an
active setup for the relevant plant, product, and week. Active runs must respect
site productivity, minimum and maximum run sizes, regular labor limits, overtime
limits, and setup-team capacity. Production consumes bill-of-material materials
at the producing plant. Regular material supply may be reduced by robustness
policies, while emergency material purchases can be used when allowed, subject
to emergency caps and additional purchase cost.

Product moves through the distribution network using the available cold-chain
lanes. Shipments from plants to distribution centers, shipments from distribution
centers to customers, and transfers between distribution centers should use only
listed lanes and remain within their weekly capacities. Plant outbound shipments
should be supported by product made at that plant in the same week.

Customer demand is served from distribution centers. For each customer, product,
and week, the plan should account for the full demand either through delivered
quantity or reported shortage. Customer service requirements must be respected,
and shortages incur product-level penalties, with higher effective penalties for
strategic public-health segments when applicable.

Distribution-center inventory is tracked week by week. Ending inventory reflects
starting stock, inbound plant shipments, inter-DC transfers, committed pipeline
receipts, outbound customer shipments, and reported end-of-week inventory. The
inventory plan should remain nonnegative, stay within freezer capacity, and
maintain required safety stock plus any next-week regional reserve specified by
the current planning policy. Positive ending inventory incurs holding cost, and
outbound DC-to-customer shipments incur warehouse handling cost.

## Multi-Step Setting

This is a dynamic replanning task. The initial step builds the first plan for
weeks 1-10. Later steps provide an updated `/app/EVENT_NOTICE.md`, revised data
under `/app/data/`, a state file under `/app/state/`, and the previously
approved plan under `/app/submissions/`.

At a replanning step, the recovery plan should begin from the current system
state rather than restarting the full horizon. Only weeks at or after the
current event week named in the step instruction should be planned. Weeks before
the event week have already been executed and should not appear in the new
decision file.

The state file provides the starting distribution-center inventory after
executed weeks. The previous approved plan remains the operational baseline for
near-term frozen commitments and for measuring replanning disruption. When a
frozen-window policy is present, the new plan should preserve the relevant
production, shipment, or transfer commitments from the approved plan within the
allowed preservation fractions. When the active planning policy assigns a
change penalty, deviations from the approved quantities for production,
plant-to-DC shipments, DC-to-customer shipments, and DC transfers contribute to
the replanning disruption cost.

Pipeline receipts represent committed inbound product or material already in
motion. They are not optional decisions. They become available in the specified
week and location and should be incorporated into the inventory or material
balance of the recovery plan.

Each event step may introduce new operating rules. The current
`EVENT_NOTICE.md` explains the disruption and any additional requirements. If a
new table introduces a new allowed decision variable, the model and output
should be updated while preserving the same six-column CSV structure.

For example, after an outbreak event introduces validated shipper requirements,
covered shipments may need to be assigned an integer number of qualified
temperature-monitoring shipper boxes. Those boxes are subject to payload
capacity, weekly availability, and box cost.

## Submission Schema

Every plan file uses the same six-column CSV schema:

```csv
variable,week,item,from,to,quantity
```

Use nonnegative quantities and omit zero-valued rows. The supported variables
are:

* `setup`: binary setup for a plant and product. Use `item=product`,
  `from=plant`, blank `to`, and quantity 0 or 1.
* `produce_regular`: regular production at a plant. Use `item=product`,
  `from=plant`, blank `to`.
* `produce_overtime`: overtime production at a plant. Use `item=product`,
  `from=plant`, blank `to`.
* `ship_plant_dc`: product shipment from a plant to a distribution center. Use
  `item=product`, `from=plant`, `to=dc`.
* `ship_dc_customer`: product shipment from a distribution center to a
  customer. Use `item=product`, `from=dc`, `to=customer`.
* `transfer_dc`: product transfer between distribution centers. Use
  `item=product`, `from=origin_dc`, `to=destination_dc`.
* `inventory`: end-of-week product inventory at a distribution center. Use
  `item=product`, `from=dc`, blank `to`.
* `shortage`: unmet customer demand. Use `item=product`, `from=customer`,
  blank `to`.
* `emergency_material`: emergency material purchase for a plant. Use
  `item=material`, `from=external`, `to=plant`.
* `validated_shipper`: integer validated shipper boxes for covered outbreak
  shipments. This variable is allowed only after an event notice introduces
  `validated_shipper_policy.csv`; use `item=product`, `from=dc`,
  `to=customer`.

The required output file name changes by step:

* Initial planning step: `/app/submissions/initial_plan.csv`

Also write the model, solve script, and solve log files named in the current
step instruction.

## Data Files

`current_week.json` identifies the active planning stage and the current event
week, which determines the remaining weeks to solve.

`weeks.csv` defines the planning calendar used by both the initial plan and
later recovery plans.

`products.csv` lists vaccine products, holding costs, and shortage penalties.
These product attributes drive inventory cost and the cost of unmet demand.

`materials.csv` provides emergency material purchase costs, while `bom.csv`
specifies the materials consumed by each unit of production. `material_supply.csv`
provides regular material availability and emergency purchase caps. During
planning, production material use should be covered by regular availability
after any robustness adjustment, supplemented by emergency material purchases
when allowed.

`plants.csv` describes weekly labor and setup-team capacities at each fill-finish
site. `plant_products.csv` identifies feasible product-site combinations and
provides productivity, run-size bounds, setup hours, and production costs. These
files determine which products can be made at which plants and how production
uses labor, overtime, and setup resources.

`warehouses.csv` describes distribution-center freezer capacity and handling
cost. `initial_inventory.csv` gives starting distribution-center inventory for
the initial planning step, while replanning steps use the current state file
instead. `safety_stock.csv` gives the minimum freezer buffer required by
distribution center and product.

`customers.csv` gives customer region, segment, and service requirements.
`demand.csv` provides weekly customer demand. The plan should serve demand
through distribution-center shipments where possible and report any remaining
unmet demand as shortage.

`plant_to_dc_lanes.csv`, `dc_to_customer_lanes.csv`, and `dc_transfer_lanes.csv`
define the available cold-chain transportation network, including lane
capacities and costs. Shipments and transfers should follow these listed lanes.

`planning_policies.csv` contains stage-specific robustness reserves, material
availability discounts, and replanning change penalties. These policies shape
how conservative the plan should be and how costly it is to deviate from the
previous approved plan.

`pipeline_receipts.csv`, when present, contains committed inbound product or
material receipts that become available in specified weeks and locations during
replanning.

`frozen_commitment_policy.csv`, when present, defines how much of the previous
approved near-term plan must be preserved during replanning.

`validated_shipper_policy.csv`, when present, defines validated shipper box
requirements for covered outbreak shipments, including the box coverage logic,
payload capacity, weekly availability, and cost.



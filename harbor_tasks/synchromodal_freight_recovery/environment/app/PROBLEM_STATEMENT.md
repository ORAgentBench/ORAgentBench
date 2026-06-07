# Synchromodal Freight Recovery

A logistics service provider must plan container movements across a multimodal
freight corridor. Customers provide origin, destination, cargo type, release
time, delivery promise, and container volume. The provider can reject some
orders at a penalty, but accepted orders must have an advance reservation plan
and a valid recourse plan for every disruption scenario.

You are helping a logistics service provider protect a three-day container
transport plan on a Rhine-Alpine style corridor. The company sells modal-free
delivery promises to shippers, then chooses a mix of inland waterway, rail, and
truck services before the week starts. After disruptions are revealed, the
dispatcher may re-plan each accepted shipment across the remaining scheduled
services and spot truck capacity.

## Planning Goal

Minimize the total policy cost. The cost includes:

- rejection penalties for orders not served,
- advance reservation costs for booked scheduled services,
- scenario operating costs for actually used services,
- extra spot-market costs when a scenario plan uses lanes not reserved for that
  order,
- transfer handling costs at intermediate terminals,
- lateness penalties after the promised due time,
- activation and under-use charges for contracted operator-day slots,
- carbon penalties when scenario emissions exceed the configured allowance, and
- a tail-risk charge based on the most expensive disruption outcomes.

## Hard Planning Rules

Every order must be either rejected or accepted. Rejected orders must have no
reserved path and no scenario plans. Accepted orders must have exactly one
reserved path and one recourse path for every listed scenario.

Each path must start at the order origin, end at the order destination, and use
only scheduled lanes from `lanes.csv`. Consecutive lanes must connect at the
same terminal and respect that terminal's minimum transfer time. The first lane
must depart no earlier than the order release time. A delivered order may arrive
late, but not beyond the maximum lateness tolerance in `config.json`.

Advance reservations consume the `booking_capacity_teu` of each lane. Scenario
recourse plans consume the disrupted scenario capacity of every used lane.
Scenario capacity starts from the lane's normal `scenario_capacity_teu` and is
modified by `scenario_lane_adjustments.csv`; cancelled lanes have zero usable
capacity.

The provider has operator-day slot contracts for rail and inland-waterway
partners. When any accepted order reserves capacity on a contracted operator's
services for a day, the plan pays that contract's activation charge and is
measured against the listed minimum booking quantity. Booking below the minimum
is allowed but pays the listed under-use charge; booking above the maximum is
not allowed. Contract days are determined by the nominal departure day of each
reserved lane.

Terminal throughput is limited by `scenario_terminal_limits.csv`. The evaluator
counts the origin loading terminal and every intermediate transfer terminal
against the matching scenario/day throughput limit. A destination arrival is not
counted as a new outbound handling move.

Some scenario-terminal-day combinations also have ordinary specialty-resource
limits in `terminal_resource_limits.csv`. Refrigerated orders consume
reefer-plug TEU at the origin loading terminal and every intermediate transfer
terminal. Hazmat orders consume hazmat-inspection TEU at those same handling
events. Exceeding the listed ordinary capacity is allowed only by paying the
listed emergency overflow cost. Missing rows mean no additional
specialty-resource charge beyond the normal terminal throughput and
compatibility rules.

Cargo compatibility matters. Refrigerated orders may only use lanes and
transfer terminals that support reefer handling. Hazmat orders may only use
lanes and terminals that allow hazmat containers. A path may not use more
transfers than the order allows.

Customer-service commitments apply across accepted orders. For each priority
class listed in `service_requirements.csv`, the accepted TEU must meet the
minimum listed value. Rejections are still allowed, but they must respect these
portfolio-level service floors.

The provider has a modal-shift commitment. Across accepted TEU, both the advance
reservation plan and every scenario plan must keep at least the configured share
of TEU on rail or inland-waterway lanes. Emergency all-road recovery is allowed
only when the rest of the plan still meets this commitment.

## Data Dictionary

`config.json` gives global risk, lateness, emissions, and modal-shift settings.

`orders.csv` lists shipment requests. Times are minutes from the beginning of
the planning horizon. `teu` is the number of containers. `late_cost_per_teu_hour`
is charged only for arrival after `due_minute`.

`terminals.csv` lists terminal capabilities. The `timezone_group` field is only
descriptive; all times are already normalized to one clock.

`lanes.csv` lists scheduled services. `depart_minute` and `arrive_minute` are
nominal times. Costs and emissions are per TEU. `booking_capacity_teu` limits
advance reservations. `scenario_capacity_teu` is the normal physical capacity
available in each scenario before disruption adjustments.

`operator_contracts.csv` lists daily reservation commitments by service
operator. The minimum is a paid-use commitment once the operator-day is active;
the maximum is a hard reservation cap.

`service_requirements.csv` lists portfolio-level accepted-TEU floors by order
priority class.

`transfer_rules.csv` gives handling time and cost for transfers at each
terminal, with cargo-specific handling increments.

`scenarios.csv` gives scenario probabilities and short descriptions.

`scenario_lane_adjustments.csv` gives scenario-specific service capacity,
departure delay, arrival delay, and spot-cost changes. Missing lane/scenario
pairs use the nominal lane values with no delay.

`scenario_terminal_limits.csv` gives terminal/day throughput limits in TEU for
each scenario.

`terminal_resource_limits.csv` gives scenario/day ordinary capacities and
overflow costs for special handling resources such as reefer plugs and hazmat
inspection slots.

## Submission Schema

Submit `submissions/solution.json` with this shape:

```json
{
  "orders": [
    {
      "order_id": "O01",
      "accept": true,
      "reserved_path": ["L05", "L16"],
      "scenario_plans": [
        {"scenario_id": "S01", "path": ["L05", "L16"]}
      ]
    }
  ]
}
```

Use one order object for every order in `orders.csv`. For accepted orders, the
scenario list must cover every scenario exactly once. For rejected orders,
`reserved_path` and `scenario_plans` must be empty.

# Reference Model

The reference model is a two-stage stochastic mixed-integer linear program.

First-stage decisions open candidate warehouses and choose inventory quantities
by warehouse and item. Second-stage variables route stock on disrupted lanes by
response period and fleet type, buy emergency stock, and account for unmet
demand for each scenario-period-zone-item.

The objective minimizes activation and pre-positioning cost plus expected
scenario-period transport, fleet dispatch, emergency procurement, unmet-demand,
and response-delay cost, with a CVaR-style tail-risk surcharge over scenario
operating costs.

Hard constraints enforce activation limits, budget, storage, cold-chain
eligibility, item stock caps, scenario demand balance, scenario warehouse stock
usability, warehouse outbound capacity, disrupted period lane capacities, fleet
trip capacity, cold-chain fleet eligibility, emergency procurement caps, period
response service targets, final zone service floors, and critical-zone
fairness.

# Reference Model

The reference model is a stochastic robust reserve-selection mixed-integer program.

Binary variables select one eligible action per parcel. Scenario-feature binary variables indicate whether accumulated habitat reaches the scenario-adjusted target. A robust-floor variable is bounded by each scenario's covered conservation value.

The objective maximizes expected covered feature value plus a weighted worst-scenario value floor, minus scaled capital and maintenance costs. Constraints enforce action eligibility, parcel conflicts, capital/maintenance/staff/nursery budgets, selected-parcel bounds, migration-corridor minimums, action-mix policy, regional selected/public-access/staff requirements, scenario feature coverage, and priority feature minimum-rate coverage.

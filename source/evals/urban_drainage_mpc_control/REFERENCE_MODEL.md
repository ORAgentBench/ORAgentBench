# Reference Model

The hidden oracle uses public data only. It creates a deterministic-equivalent
MIP over all scenarios and slots.

Main modeled quantities:

- per-scenario, per-slot control volumes for every pump or gate;
- binary activity and start indicators for controls;
- basin storage, delayed transfer arrivals, and overflow after each slot;
- final-storage excess variables;
- district expected-overflow excess variables;
- CVaR auxiliary variables for the scenario-cost tail.

The model enforces the public rules: locked prefix nonanticipativity, control
availability and maximum volume, minimum positive pump runs, ramp limits, group
active limits, control and group start budgets, rolling group duty limits,
source-basin water availability, delayed inter-basin arrivals, basin storage
balance with overflow, treatment capacity, outfall tide limits, and final
storage soft penalties.

The objective minimizes expected scenario operating/damage cost plus the
configured tail-risk term and district service penalty. The evaluator recomputes
the same score independently from the submitted CSV rather than trusting solver
variables.

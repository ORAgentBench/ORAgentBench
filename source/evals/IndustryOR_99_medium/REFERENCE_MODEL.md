# Reference Model

The reference model uses binary choice variables for each
component/spare-level pair. It maximizes the sum of selected log reliabilities,
which is equivalent to maximizing the product of selected component
reliabilities.

Main constraints:

- exactly one spare level per component,
- total cost, weight, standby-power, and spare-count limits,
- zone area and zone weight limits,
- supplier spare-unit and spend concentration limits,
- safety-critical reliability floors,
- pairwise interface-balance rules.

The model preserves the seed's spare-allocation reliability core while adding
realistic engineering packaging and sourcing rules.

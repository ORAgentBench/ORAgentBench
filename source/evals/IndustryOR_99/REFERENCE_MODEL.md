# Reference Model

The reference model uses binary choice variables for each
component/spare-level pair. It uses log reliabilities and maximizes a continuous
lower bound on every mission profile's derated serial log reliability, which is
equivalent to maximizing the worst mission-profile reliability.

Main constraints:

- exactly one spare level per component,
- total cost, weight, standby-power, and spare-count limits,
- zone area and zone weight limits,
- supplier spare-unit and spend concentration limits,
- safety-critical reliability floors,
- pairwise interface-balance rules,
- mission-profile reliability floors,
- worst-profile log-reliability objective.

The model preserves the seed's spare-allocation reliability core while adding
realistic engineering packaging, sourcing, and environmental derating rules.

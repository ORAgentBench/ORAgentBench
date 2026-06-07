# Reference Model

The reference model is a multi-stage distributionally robust mixed-integer
network-flow model. First-stage variables choose warehouse openings, supplier
activation, initial safety stock, and reserved surge capacity. Scenario-period
recourse variables choose production, inbound supplier-to-warehouse flow,
warehouse-to-clinic dispatch by fleet, emergency purchases, unmet demand, and
warehouse inventory. Positive production uses supplier-item setup binaries to
enforce maximum daily line starts, minimum batch sizes, and setup-hour
consumption. Warehouse inventory separates immediately available stock from
receipts held for item-specific quality release.

The objective minimizes first-stage cost plus empirical expected scenario
operating cost, a CVaR-style tail term, and an L1/Wasserstein-style
distributional stress premium represented by the span of scenario recourse
costs. The model includes service floors, critical-clinic equity, clinic
receiving and cold-storage caps, lane disruption, fleet eligibility, supplier
capacity availability, warehouse availability, production setups, cold-chain
quality release, and oxygen-cylinder returns.

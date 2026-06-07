# Reference Model

The reference solver is a compact stochastic assignment MIP. Binary variables assign accepted booking requests to compatible aircraft. Scenario constraints enforce realized weight and volume capacity after applying scenario-specific aircraft multipliers. Additional constraints enforce cold-chain handling limits and segment service floors over expected realized demand.

The objective maximizes expected freight profit minus expected lost-booking penalties, expected carbon-overage cost, and a maximum-scenario priority shortfall penalty.

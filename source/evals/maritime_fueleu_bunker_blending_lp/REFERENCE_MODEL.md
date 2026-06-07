# Reference Model

The hidden oracle solves a two-stage stochastic LP. First-stage variables are monthly contract lift tonnes by port and fuel. Recourse variables are scenario spot purchase tonnes, voyage fuel-energy allocations, and shore-power energy. The LP minimizes fixed contract cost plus expected scenario operating cost plus a CVaR term for upper-tail total scenario cost.

Constraints enforce voyage energy coverage, shore-power bounds, fuel eligibility and per-voyage share limits, low-flashpoint pilot-fuel support, contract and spot supply bounds, tank turnover bounds, scenario-level GHG intensity, fleet renewable share, route renewable share, and the CVaR epigraph.

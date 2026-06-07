# Reference Model

The oracle solves a two-stage stochastic LP. First-stage variables are weekly fiber contracts. Recourse variables are scenario spot purchases, machine-grade production, source-machine-grade furnish flows, ending inventory, and demand shortfall. The objective is expected cost plus a CVaR upper-tail risk charge.

Constraints enforce contract and spot availability, source material balance, machine-grade eligibility, banned source-grade pairs, production-furnish yield balance, grade quality blending, recycled-share ranges, machine weekly capacity, deinking and COD limits, inventory balance, warehouse capacity, shortfall caps, and final inventory targets.

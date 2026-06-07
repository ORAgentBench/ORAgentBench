# Reference Model

The reference solver uses a compact two-stage stochastic MIP. First-stage variables stage integer trucks and Type I / Type IV gallons at each deicing zone. Scenario recourse variables serve integer numbers of flights by bank and zone. The model minimizes staging cost plus expected delay, cancellation, runoff, and worst-scenario service-shortfall costs.

Eligibility is determined from public zone side and aircraft class fields. Central and overflow zones may serve multiple runway sides, subject to aircraft size capability.

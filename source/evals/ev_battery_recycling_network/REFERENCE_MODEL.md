# Reference Model

The reference implementation is a PySCIPOpt MILP over the public data.

Decision structure:

- Binary opening variables for candidate collection hubs and testing centers.
- Continuous source-market-preserving flow variables for:
  - market to collection hub,
  - collection hub to testing center,
  - testing center to downstream outlet.

Main constraints:

- Full collection of every market and chemistry volume.
- Flow conservation by source market, chemistry, collection hub, and testing
  center.
- Facility capacity and minimum-throughput constraints linked to opening
  decisions.
- Lane capacity and chemistry eligibility.
- NMC hub certification.
- Testing-center remanufacturing certification.
- Audit-upgrade requirement for low-traceability markets before
  remanufacturing.
- Market-level audited-testing share floors.
- Damaged-pack high-value recovery caps.
- Chemistry-specific high-value, second-life, recycling, hydromet, pyromet,
  and disposal policy shares.
- Total carbon cap.

Objective:

Minimize fixed opening costs plus transportation, handling, testing,
processing, and carbon costs minus recovered-value credits.

The reference solver writes only the public `solution.csv` schema and then
validates it with the hidden evaluator.

# Reference Model

The reference model is a two-stage stochastic mixed-integer maximization model.

First-stage decisions open lines, assign labor hours, and allocate integer QC tests. Scenario recourse decisions choose 0.1-ton processing quantities by scenario, batch, and eligible line, and scenario commodity sales. Processing quantities are integer scaled tons; sales are continuous.

The objective maximizes expected commodity revenue minus line fixed costs, assigned labor, QC testing, variable processing cost, residue disposal, unprocessed-material penalties, contract shortfall penalties, and a worst-scenario priority-contract tail penalty.

The model enforces line family opening requirements, labor and QC budgets, line-level staffing bounds, stream eligibility, wet-stream restrictions, QC gating for high-contamination and mixed batches, scenario capacity/labor limits, batch availability, priority municipal processing floors, recovered commodity balances, and contract sales caps.

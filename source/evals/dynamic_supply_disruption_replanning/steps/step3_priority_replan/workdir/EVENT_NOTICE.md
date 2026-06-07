# Week 4 Event Notice

At the start of week 4, the strategic account places a priority insertion for weeks 4-6. The request adds high-priority demand for `P_PLUS`, `P_COLD`, `P_CORE`, and `P_RAPID`.

The file `/app/data/demand.csv` has been replaced with the current demand table that includes the priority insertion.

Weeks 1-3 have already executed. Replan weeks 4-8 from `/app/state/week4_state.json`.

Two additional operating files are now available:

- `/app/data/frozen_commitment_policy.csv` describes near-term production and shipment commitments that have already been released to plants, carriers, or customers. Your revised plan must keep those committed quantities within the stated fractions of the prior approved plan.
- `/app/data/pipeline_receipts.csv` lists materials and products already in transit. These receipts are not new decisions; include them when balancing material availability and distribution-center inventory.

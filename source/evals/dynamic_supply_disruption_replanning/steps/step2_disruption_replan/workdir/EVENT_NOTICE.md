# Week 2 Event Notice

At the start of week 2, a supplier sterilization hold reduces near-term material availability:

- `MAT_B` at `PL_EAST` is sharply reduced in weeks 2-3.
- `MAT_C` at `PL_CENTRAL` is sharply reduced in weeks 2-3.
- `MAT_D` at `PL_WEST` is sharply reduced in weeks 2-3.

Emergency spot purchases are available but limited and expensive. The file `/app/data/material_supply.csv` has been replaced with the current week 2 availability table.

Week 1 has already executed. Replan weeks 2-8 from `/app/state/week2_state.json`.

Two additional operating files are now available:

- `/app/data/frozen_commitment_policy.csv` describes near-term production and shipment commitments that have already been released to plants, carriers, or customers. Your revised plan must keep those committed quantities within the stated fractions of the prior approved plan.
- `/app/data/pipeline_receipts.csv` lists materials and products already in transit. These receipts are not new decisions; include them when balancing material availability and distribution-center inventory.

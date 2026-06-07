# Reference Model

The reference model is a mixed-integer production planning formulation.

- Continuous variables allocate units by month, stage, machine, and product on
  eligible route rows.
- Continuous variables ship units by month, product, and customer channel.
- Binary variables activate product setups by month.
- Continuous overtime variables price machine usage above regular capacity.

The compact formulation links total A-stage production, total B-stage
production, and total shipments for each month-product pair. It avoids
part-level sequencing and uses route eligibility, setup bounds, family caps,
materials, demand, contracts, and cleaning conflicts directly from public data.

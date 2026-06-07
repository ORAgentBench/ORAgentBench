# Reference Model

The reference model is a mixed-integer production planning formulation.

- Continuous variables allocate units by month, stage, machine, and product on
  eligible route rows.
- Continuous variables ship units by month, product, and customer channel.
- Binary variables activate product setups by month.
- Continuous overtime variables price machine usage above regular capacity.
- Continuous implicit inventory balances carry finished goods across months.
- Binary campaign-start and continuation variables encode setup transitions.

The compact formulation links total A-stage production and total B-stage
gross completion for each month-product pair, applies B-route good yields and
product-specific release lags to determine newly released finished goods, then
balances released inventory against shipments. It avoids part-level sequencing
and uses route eligibility, setup bounds, setup-hour capacity loads, campaign
restart/continuation crew rules, family caps, materials and reserves, demand,
contracts, channel-mix windows, inventory policies, quality pipeline caps, and
cleaning conflicts directly from public data.

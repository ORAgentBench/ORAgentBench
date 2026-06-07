# IndustryOR_27_medium Hidden Evaluation

This hidden evaluation validates the Meridian Components two-stage factory plan.
It checks the public CSV schema, route eligibility, two-stage production and
shipment balance, machine capacity and overtime limits, material availability,
demand and service rules, setup links, family campaign limits, contract
commitments, cleaning conflicts, and the reported profit objective.

Quality and maintenance tables are public context only. Hard route and capacity
effects are carried by `process_routes.csv` and `machine_month_capacity.csv`.

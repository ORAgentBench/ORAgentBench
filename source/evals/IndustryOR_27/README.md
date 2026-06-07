# IndustryOR_27 Hidden Evaluation

This hidden evaluation validates the Meridian Components two-stage factory plan.
It checks the public CSV schema, route eligibility, two-stage production and
finished-goods inventory balance, machine capacity and overtime limits with
setup-hour loads, route yield and quality-release lag, unreleased pipeline
caps, material availability and reserve rules, demand and service rules,
channel-mix windows, setup links, campaign restart/continuation crew rules,
family campaign limits, contract commitments, cleaning conflicts, and the
reported profit objective.

Quality and maintenance tables are public context only. Hard route and capacity
effects are carried by `process_routes.csv`, `machine_month_capacity.csv`, and
the additional public policy tables.

# Agent Brief

Plan a 2026 marine-fuel procurement and voyage fuel-allocation program for a liner carrier subject to FuelEU-style carbon-intensity pressure, EU ETS exposure, uncertain fuel prices, and port-level supply limits.

Read `/app/PROBLEM_STATEMENT.md` and every table in `/app/data`. Create `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

# Maritime FuelEU Bunker Blending LP

## Planning setting

A liner shipping carrier is preparing its annual bunker plan for a mixed fleet. The carrier can reserve monthly contract fuel lifts at each bunker port before price and supply conditions are known. After each market scenario is observed, it can buy additional spot fuel, allocate fuels to each scheduled voyage, and use shore power at ports where it is available.

Your goal is to minimize the expected annual cash cost plus a tail-risk charge on high-cost market scenarios. Costs include contract fuel, scenario-dependent spot fuel, shore-power electricity, and EU ETS carbon exposure.

## Operational rules

Every voyage must receive enough energy for sea operation and any berth load not covered by shore power. Shore-power use is limited by the port's monthly capacity and by the voyage's berth demand. Some EU port calls require a minimum shore-power share when the port has OPS capability.

Each vessel class can only use compatible fuels. Some alternative fuels are low-flashpoint or pilot-fuel technologies; when they are used on a voyage, the same voyage must also carry enough drop-in pilot fuel for that vessel class. Compatibility tables also cap the share that certain fuel families may provide on a single voyage.

Monthly contract lifts must respect the contract table. Scenario spot purchases must respect the scenario supply table. In each scenario, the total fuel mass used from a port, month, and fuel cannot exceed contract lifts plus spot purchases, and total lifted mass cannot exceed that port-fuel working tank limit.

The plan must satisfy fleet-wide low-carbon rules in every scenario. These include a maximum annual well-to-wake GHG intensity, a minimum annual renewable-energy share, and route-specific renewable-energy expectations. The carbon calculation uses the public fuel factors and the route EU ETS exposure factors.

## Data

- `ports.csv`: bunker ports, region, shore-power availability, shore-power price, and monthly OPS capacity.
- `fuels.csv`: fuel families, energy density, contract and base spot prices, well-to-wake GHG intensity, ETS carbon factors, and renewable/low-flashpoint flags.
- `vessel_classes.csv`: vessel class descriptions and pilot-fuel ratios.
- `fuel_eligibility.csv`: compatible vessel-class/fuel pairs and per-voyage maximum energy shares.
- `route_rules.csv`: route-specific renewable-energy expectations and EU ETS coverage factors.
- `voyages.csv`: scheduled voyage groups, month, departure port, vessel class, route, sea energy, berth energy, and minimum OPS share.
- `contract_limits.csv`: monthly contract lower/upper lift bounds and working tank limits by port and fuel.
- `scenarios.csv`: scenario probabilities, carbon prices, and supply-disruption descriptors.
- `scenario_fuel_prices.csv`: scenario fuel price multipliers.
- `spot_supply.csv`: scenario-specific spot supply limits by month, port, and fuel.
- `config.json`: tolerance and fleet-level compliance settings.

## Submission schema

Write `/app/submissions/solution.csv` with exactly these columns:

`row_type,scenario_id,month,port_id,voyage_id,fuel_id,value`

Allowed row types:

- `contract`: first-stage contract lift in tonnes. Leave `scenario_id` and `voyage_id` blank.
- `spot`: scenario spot purchase in tonnes. Fill `scenario_id`, `month`, `port_id`, and `fuel_id`; leave `voyage_id` blank.
- `burn`: scenario voyage fuel energy in MWh. Fill `scenario_id`, `month`, `port_id`, `voyage_id`, and `fuel_id`.
- `shore_power`: scenario shore-power energy in MWh. Fill `scenario_id`, `month`, `port_id`, and `voyage_id`; leave `fuel_id` blank.

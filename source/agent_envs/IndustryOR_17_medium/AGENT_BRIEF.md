# Agent Brief: Cascadia Relay Recovery Drops

You are an optimization agent helping Cascadia Emergency Networks plan aerial
repair-kit drops for damaged communication relay sites after a winter storm.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- the relay sites, repair-kit payload types, and aircraft fleet,
- the response periods and their access/capacity limits,
- weather scenarios and their mission-probability floors,
- all parameters read from the data files,
- integer drop-count decisions by period, aircraft, relay, and payload type,
- the weighted weather-scenario probability objective for restoring enough relays,
- stock, fuel, crew-preparation, aircraft availability, aircraft-payload
  compatibility, relay eligibility, per-relay safety, and district coverage
  constraints, including cumulative period targets.

After the model is written, implement and solve it with `PySCIPOpt` in the local
`or` conda environment. Set `SCIP relative gap = 0.0005`. An exact enumeration
or dynamic-programming layer may be used inside the solver if it is clearly
documented in `submissions/model.md` and `submissions/solve_log.md`.

## Business Setting

The seed problem is the probabilistic bomber allocation problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `17`, the sixth Hard instance. This
task preserves the mathematical core without the military framing: two payload
types, one payload per trip, distance-dependent loaded and empty fuel use,
limited payload stock, and independent success probabilities by target and
payload type. Success means restoring enough critical relay sites.

Cascadia now has five damaged relay sites. Heavy repair kits and light repair
kits can be delivered by a small mixed aircraft fleet. The emergency air desk
has three response windows. Each window has its own trip, fuel, and
crew-preparation capacity; each aircraft also has period-specific availability
and sortie limits. Some relays are reachable only in certain windows, and
weather quality changes the effectiveness of a drop by window and scenario.

A drop at a relay has an independent probability of restoring that relay,
depending on the relay, kit type, access-window effectiveness multiplier, and
weather scenario multiplier. Multiple drops to the same relay compound the
chance of recovery.

The mission succeeds if at least three relay sites are restored. Maximize the
scenario-weighted mission-success probability while meeting the minimum
mission-probability floor listed for each weather scenario.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/relays.csv`
- `data/payload_types.csv`
- `data/payload_stock.csv`
- `data/aircraft_fleet.csv`
- `data/aircraft_payload_compatibility.csv`
- `data/aircraft_period_capacity.csv`
- `data/relay_aircraft_diversity.csv`
- `data/periods.csv`
- `data/period_capacity.csv`
- `data/relay_period_access.csv`
- `data/weather_scenarios.csv`
- `data/scenario_period_relay_effects.csv`
- `data/district_period_targets.csv`
- `data/relay_payload_effectiveness.csv`
- `data/relay_payload_eligibility.csv`
- `data/district_requirements.csv`
- `data/operations_budget.csv`
- `data/weather_risk_notes.csv`
- `data/supplier_context.csv`
- `data/historical_outage_context.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,period,aircraft,relay,payload_type,trips
drop,P1,CARGO_HAWK,R_NORTH_PASS,HEAVY_REPAIR,2
drop,P2,SWIFT_MEDIC,R_NORTH_PASS,LIGHT_REPAIR,1
```

Each `trips` value is a whole number of one-payload flights. Rows with zero
trips are allowed, but are not required.

## Success Criteria

- Every relay and payload type must appear in the public data.
- Drop counts must be nonnegative whole numbers.
- Total use of each payload type must not exceed stock.
- Total mission fuel must not exceed the fuel budget.
- Total crew preparation hours must not exceed the preparation budget.
- Each response period must stay within its own trip, fuel, and preparation
  capacity.
- Each aircraft must be available in the assigned period and stay within its
  period trip, fuel, preparation, and mission trip limits.
- Relays with aircraft-diversity rules may not receive more trips from one
  aircraft than the listed relay-specific cap.
- Each aircraft may only carry compatible payload types.
- Drops may be assigned only to relay-payload pairs marked eligible.
- Drops may be assigned only in periods where that relay is accessible and must
  respect the relay-period maximum.
- Each relay's total drop count must stay within its safety cap.
- Every district must receive at least the required number of total drops and
  have at least the required number of relays actively served.
- Cumulative district targets by period must be met by the end of the
  corresponding response window.
- The reported plan should maximize the scenario-weighted probability that at
  least three relay sites are restored while respecting each weather scenario's
  minimum mission-probability floor.

# Agent Brief: Naloxone Drone Response Network

You are advising a city public-health command center that is piloting drone
delivery of naloxone kits for opioid overdose calls. The city has candidate
launch bases, a limited weekly fleet budget, uncertain call surges, weather and
airspace disruptions, and equity commitments for neighborhoods with different
historical ambulance response times.

This benchmark evaluates whether you can turn a stochastic emergency-response
packet into a defensible optimization model or a carefully validated hybrid
method. A direct monolithic model can be hard to solve within the five-minute
benchmark budget because the plan combines facility activation, fleet sizing,
scenario-specific dispatch policies, queueing congestion, response-time risk,
inventory reserves, and fairness targets. Build a feasible policy first, then
improve it with a fast MIP, decomposition, local repair, tabu search
multi-start, or another documented heuristic if that is more reliable under the
time limit.

Use `PySCIPOpt` if you build an exact or matheuristic model. Set SCIP's
relative gap target to `0.0005` when you use a MIP. If your solve hits a time
limit, submit the best feasible policy you have and explain the checks you ran
in `submissions/solve_log.md`.

## Situation

The city may open several drone launch bases and assign drones plus naloxone
kits to those bases for the coming week. For each stress scenario, every
response zone needs a dispatch plan: a drone base when drone service is allowed
and attractive, or the ground EMS fallback when drone service is not possible.
High-priority zones also need a backup drone base in flyable scenarios.

The command center will score a policy using weekly cost, expected response
performance, tail-scenario response risk, avoidable mortality risk, ground EMS
fallback burden, and equity gaps across neighborhood groups. The public data is
written as operational tables rather than a solver recipe; read every data file
before modeling.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/candidate_bases.csv`
- `data/demand_zones.csv`
- `data/scenarios.csv`
- `data/equity_requirements.csv`
- `data/district_ground_capacity.csv`
- `data/air_corridor_rules.csv`
- `data/base_zone_exceptions.csv`
- `data/base_region_staffing.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record those checks in
`submissions/solve_log.md`.

## Required Output

Create these artifacts under `submissions/`:

- `model.md`: your interpretation of the planning problem and the optimization
  or heuristic method you used.
- `solve.py`: the script used to create the submitted policy.
- `solution.csv`: the base activation and scenario dispatch policy.
- `solve_log.md`: commands run, method status, objective or score if available,
  and feasibility checks.

The `solution.csv` file must have exactly these columns:

```csv
row_type,scenario_id,zone_id,base_id,backup_base_id,drones,kits,mode,priority
```

Use one `base` row for every candidate base. In a `base` row, fill `base_id`,
`drones`, and `kits`; leave `scenario_id`, `zone_id`, `backup_base_id`, and
`priority` blank; set `mode` to `open` or `closed`.

Use one `dispatch` row for every combination of scenario and response zone. In
a `dispatch` row, fill `scenario_id`, `zone_id`, `mode`, and `priority`. When
`mode` is `drone`, provide an open `base_id`; for high-priority zones in
flyable scenarios, also provide a different open `backup_base_id`. When `mode`
is `ground`, leave both base fields blank.

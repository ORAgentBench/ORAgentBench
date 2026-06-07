# Integrated Airport Gate Assignment

This environment turns recent airport gate-assignment research into a
medium-size optimization-modeling benchmark. It is inspired by:

- "Learning-driven feasible and infeasible tabu search for airport gate
  assignment", European Journal of Operational Research, 2022.
- "Robust flight-to-gate assignment with landside capacity constraints",
  Transportation Planning and Technology, 2021.

The public task is in `AGENT_BRIEF.md` and `PROBLEM_STATEMENT.md`. Data is under
`data/`. Submit artifacts under `submissions/`.

## Instance Scale

- 20 flights
- 8 contact gates
- 2 terminals
- remote apron capacity
- 16 landside facility-capacity rows
- 4 same-aircraft rotation rows
- 2 MARS flexible gate-pair rows
- 24 handler-capacity rows
- adjacent-gate safety conflicts
- 8 passenger connection flows

The instance is deliberately moderate. The modeling challenge is to combine
gate compatibility, robust occupancy conflicts, adjacent-gate safety envelopes,
MARS flexible stand blocking, same-aircraft gate continuity, remote stand usage,
handler team capacity, landside capacity, and connection walking into one
optimization model.

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: business problem statement and data schema.
- `data/config.json`: scoring weights and formulas.
- `data/flights.csv`: flight schedule and passenger metadata.
- `data/gates.csv`: gate capabilities and passenger walking data.
- `data/facility_capacity.csv`: landside capacity rows.
- `data/adjacent_gate_conflicts.csv`: adjacent-gate safety constraints.
- `data/mars_gate_groups.csv`: flexible MARS gate-pair constraints.
- `data/aircraft_rotations.csv`: same-aircraft continuation constraints.
- `data/handler_capacity.csv`: ground-handler bank capacity constraints.
- `data/connections.csv`: important passenger transfer flows.
- `data/source/provenance.json`: source and transformation assumptions.
- `submissions/solution_template.csv`: required solution shape.

Expected agent deliverables are `submissions/model.md`,
`submissions/solve.py`, `submissions/solution.csv`, and
`submissions/solve_log.md`.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/airport_gate_assignment/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

## Data Synthesis And Anonymization

The source papers discuss real airport gate-assignment operations and real or
benchmark instances. This benchmark uses anonymized flight, gate, terminal, and
facility identifiers rather than reproducing a named airport schedule.

The data is synthetic but structurally faithful: aircraft classes, traffic
regions, robust gate occupancy, remote-apron options, terminal capacities, and
connection flows mirror realistic airport planning rules. Same-aircraft
rotations, MARS stands, and handler capacities are also synthetic, but they are
based on common gate-control planning constraints. The scale is reduced so the
task tests formulation quality rather than large-scale heuristic search.

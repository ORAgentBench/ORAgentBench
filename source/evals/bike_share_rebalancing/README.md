# Overnight Bike-Share Rebalancing

This environment turns a recent real-world bike-share rebalancing setting into
a medium-size optimization-modeling benchmark. It is inspired by:

- Article: "A Data-Driven Optimization Framework for Static Rebalancing
  Operations in Bike Sharing Systems", INFORMS Journal on Computing, 2024.
- Public repository: https://github.com/INFORMSJoC/2022.0182

The public task is in `AGENT_BRIEF.md` and `PROBLEM_STATEMENT.md`. Data is under
`data/`. Submit artifacts under `submissions/`.

## Instance Scale

- 16 stations
- 2 depots
- 3 rebalancing trucks
- 10 neighborhood guardrail groups
- classic-bike and e-bike target bands, access windows, first-wave inventory
  rules, shared curb conflicts, truck total capacity, e-bike rack capacity,
  depot stock balance by bike type, and route timing constraints

The instance is deliberately moderate. The modeling challenge is to recognize
the combined routing, pickup-and-delivery, inventory, and policy logic from
natural-language operations notes.

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: business problem statement and data schema.
- `data/config.json`: travel formula, scoring weights, source links.
- `data/depots.csv`: depot stock and coordinates.
- `data/vehicles.csv`: truck shifts, capacities, and costs.
- `data/stations.csv`: station inventories by bike type, target bands, and
  service rules.
- `data/neighborhood_targets.csv`: final neighborhood inventory guardrails.
- `data/curbside_conflicts.csv`: station groups whose service intervals may not
  overlap.
- `data/source/provenance.json`: source and transformation assumptions.
- `submissions/solution_template.csv`: required solution shape.

Expected agent deliverables are `submissions/model.md`,
`submissions/solve.py`, `submissions/solution.csv`, and
`submissions/solve_log.md`.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/bike_share_rebalancing/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

## Data Synthesis and Anonymization

The source paper and repository describe real Citi Bike static rebalancing
operations. This benchmark keeps the operational structure but uses an
anonymized, scaled instance rather than raw citywide station records.

Station names, depots, coordinates, truck identifiers, and target bands are
benchmark labels. They are constructed to reflect plausible New York operating
patterns without exposing any proprietary dispatch plan. The instance is meant
to test formulation quality, not data scraping or large-scale routing
performance.

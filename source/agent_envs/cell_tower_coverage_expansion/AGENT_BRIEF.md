# Agent Brief: Metro Cell Tower Coverage Expansion

You are an optimization agent helping a regional telecom team plan a cell-tower
deployment program. Read `/app/data`, write a mathematical model, implement a
PySCIPOpt solver, and submit `model.md`, `solve.py`, `solve_log.md`, and
`solution.csv` under `/app/submissions`.

The original seed is line 55 of `OptMATH_Bench_166.jsonl`: a budgeted maximum
coverage problem with binary tower-build and area-covered decisions. This task
keeps that core but expands it into a more realistic deployment model.

Your model should include:

- binary tower build decisions,
- binary assignment decisions from built towers to demand areas,
- budget, tower capacity, and max-assignment limits,
- area assignment and feasible radio-link rules,
- global fiber-ready and backup-power deployment requirements,
- backhaul-group capacity, active-tower, and fiber-readiness rules,
- district-level population, enterprise-device, and critical-area service
  floors,
- tower-type mix rules,
- critical-area latency and resilience rules,
- interference pair restrictions,
- a profit-style objective balancing covered service value against recurring
  operating and backhaul lease burden.

Use an aggregate maximum-coverage MIP over the public feasible coverage links.
Do not create a geographic grid or try to infer extra links beyond the CSV data.

## Required Files

Create:

- `/app/submissions/model.md`
- `/app/submissions/solve.py`
- `/app/submissions/solve_log.md`
- `/app/submissions/solution.csv`

`solution.csv` must have this exact schema:

```csv
row_type,tower_id,area_id,value
build,T01,,1
serve,T01,A01,1
```

Use `build` rows to activate towers and `serve` rows to assign one demand area
to one activated tower. Omit zero-valued rows.

## What To Inspect

- `data/config.json`
- `data/candidate_towers.csv`
- `data/demand_areas.csv`
- `data/coverage_links.csv`
- `data/backhaul_groups.csv`
- `data/district_requirements.csv`
- `data/tower_type_rules.csv`
- `data/interference_pairs.csv`

## Success Criteria

- The total build cost must stay within budget.
- Areas may only be served through listed feasible coverage links.
- Each served area may be assigned to at most one tower.
- Every served area must meet its minimum signal score, and critical areas must
  also meet the critical latency and resilience rules.
- Tower throughput and area-count capacities must be respected.
- Global fiber-ready and backup-power requirements must be met.
- Backhaul group limits and district service floors must be met.
- Tower-type mix rules and interference restrictions must be respected.
- The plan should maximize covered service value net of operating and backhaul
  burden.

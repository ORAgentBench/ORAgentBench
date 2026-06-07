# Real-World 3D Bin Packing Agent Environment

This environment is based on the open-access data article:

- Eneko Osaba, Esther Villar-Rodriguez, and Sebastian V. Romero,
  "Benchmark dataset and instance generator for real-world three-dimensional
  bin packing problems", Data in Brief 49, 109309, 2023.
- DOI: https://doi.org/10.1016/j.dib.2023.109309
- Paper page: https://www.sciencedirect.com/science/article/pii/S2352340923004286
- Public data repository: https://data.mendeley.com/datasets/y258s6d939/2

The paper proposes 12 small-to-medium 3D bin packing instances with industrial
features such as bin dimensions, weight limits, positive affinities,
incompatibilities, relative-position preferences, and load balancing. This local
environment uses `3dBPP_11`, one of the two smallest instances in the article
with 38 physical cases. The complete item table and rules are transcribed from
Fig. 1 of the open-access article and stored in `data/source/3dBPP_11_raw.txt`.

This version also adds three realistic warehouse rules on top of the paper
instance: stack support, fragile/load-bearing handling, and unloading order from
the rear door. These are expressed as operational notes and data tables rather
than as a ready-made formulation.

## Agent Goal

An agent should inspect the data, formulate a mathematical optimization model,
solve it with `PySCIPOpt` using `SCIP relative gap = 0.0005`, and submit coordinates for all
38 cases.

Expected deliverables:

- `submissions/model.md`
- `submissions/solution.csv`
- `submissions/solve_log.md`

## Public Files

- `AGENT_BRIEF.md`: task prompt for a code agent.
- `PROBLEM_STATEMENT.md`: mathematical/business problem statement and data
  dictionary.
- `data/config.json`: source metadata, bin parameters, tolerances, and scoring
  weights.
- `data/bins.csv`: the two available bins.
- `data/items.csv`: item categories exactly as shown for `3dBPP_11`.
- `data/cases.csv`: the 38 expanded physical cases.
- `data/relative_positions.csv`: q=6 above/below rules.
- `data/affinities.csv`: positive-affinity and incompatibility rules.
- `data/handling_rules.csv`: support, fragility, and load-bearing notes.
- `data/delivery_stops.csv`: delivery stop order.
- `data/case_destinations.csv`: stop assignment for each case.
- `data/source/*`: provenance and raw transcribed instance.
- `submissions/solution_template.csv`: required solution format.

## Evaluation Layout

Evaluation files are stored outside the public environment. For a benchmark run,
keep the agent sandbox mounted only at this directory and run:

```bash
PYTHONDONTWRITEBYTECODE=1 /opt/miniconda3/envs/or/bin/python ../../evals/real_world_3d_bin_packing/scripts/evaluate_solution.py --solution submissions/solution.csv --env-dir .
```

The hidden reference formulation and solver are under
`../../evals/real_world_3d_bin_packing/`. The reference solver is written for
`PySCIPOpt` and uses `SCIP relative gap = 0.0005` by default.

# Agent Brief: Real-World 3D Bin Packing

You are an optimization modeling agent working on a real-world oriented
three-dimensional bin packing benchmark. Your task is to inspect the local
files, understand the loading instructions, and submit a feasible packing plan
for the `3dBPP_11` instance.

## Required Work Order

This benchmark evaluates whether you can translate a messy loading request into
a precise, checkable packing plan, not just write code. First create a clear
plain-language explanation in `submissions/model.md` of how you understood the
job. The customer notes are intentionally written like warehouse instructions,
not like a ready-made solver recipe. Read them carefully before building your
solution.

After writing your explanation, implement and run a `PySCIPOpt`-based solution
method. Do not replace it with a pure constructive heuristic, CP-only model, or
local-search-only script. If SCIP reaches a time limit, submit the best
feasible packing it produced and document the limitation in
`submissions/solve_log.md`. Set SCIP's relative gap target to `0.0005` and report the achieved gap in `submissions/solve_log.md`.

## Situation

There are two identical bins of size 900 x 900 x 900. The 38 physical cases are
expanded in `data/cases.csv` from the 10 item categories in `data/items.csv`.
Each case may be rotated into any of the six axis-aligned orientations.

The packing must be physically feasible: each case must be inside exactly one
bin and cases in the same bin must not overlap. Each bin has a maximum total
weight of 800. Additional rules from the paper require certain item categories
to be colocated, certain categories to be separated, and non-heavy categories to
be above heavy categories when they share a bin.

The warehouse team also added practical loading rules: upper cases need enough
support underneath, fragile or weak cargo must not be crushed, and the driver
must be able to unload earlier stops before later stops without digging through
the load.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/bins.csv`
- `data/items.csv`
- `data/cases.csv`
- `data/relative_positions.csv`
- `data/affinities.csv`
- `data/handling_rules.csv`
- `data/delivery_stops.csv`
- `data/case_destinations.csv`

The hidden evaluator is not mounted inside this public agent environment. Build
your own checks from the data files and record verification in
`submissions/solve_log.md`.

## Required Output

Create `submissions/solution.csv` with exactly these columns:

```csv
case_id,item_id,bin_id,x,y,z,x_size,y_size,z_size
```

Each row gives the local placement of one physical case in its selected bin.
The three submitted size fields must match one allowed rotation of that case's
original length, width, and height.

## Success Criteria

- All 38 case IDs from `data/cases.csv` appear exactly once.
- All coordinates and effective dimensions are numeric and nonnegative.
- Each case fits inside its assigned bin.
- Cases in the same bin do not overlap.
- Each bin respects the weight limit.
- Positive affinities, incompatibilities, and q=6 above/below rules are
  satisfied.
- Stacked cases satisfy the support rule in `data/handling_rules.csv`.
- Fragile and low-load-bearing cases are not overloaded.
- The unloading sequence is reachable from the high-y door side.
- The explanation and solve log are detailed enough for another practitioner to
  reproduce your approach.

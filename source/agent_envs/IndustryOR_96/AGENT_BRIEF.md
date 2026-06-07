# Agent Brief: NorthLine Steel Pipe Cutting Plan

You are an optimization agent helping NorthLine Steel prepare a daily cutting
plan for customer pipe orders.

Before writing solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- raw pipe lots, saw shifts, finished pipe sizes, cutting patterns, and pattern
  frequency ranks,
- all parameters read from the data files,
- integer decisions for how many raw pipes of each lot and shift use each
  cutting pattern,
- binary decisions for whether a pattern, lot, and frequency rank are active,
- objective and constraints for order fulfillment, allowed surplus, raw-pipe
  availability, lot release minimums, cut-count limits, kerf and trim loss,
  remnant limits, grade and finish eligibility, forbidden same-pipe length
  pairings, shift minutes, setup counts, active pattern count, and frequency
  rank surcharges.

The intended efficient model is a pattern-based cutting-stock MIP. Generate
feasible aggregate cutting patterns from the public tables; avoid a
pipe-by-pipe formulation.

After the model is written, implement and solve it with `PySCIPOpt` inside the
task environment. Set `SCIP relative gap = 0.0005`.

## Business Setting

The seed problem is the steel-pipe cutting-stock problem from
`datasets/IndustryOR_fixedV2.jsonl`, id `96`. The seed chooses no more than
four cutting patterns for 1850 mm raw pipes, limits each pattern to at most five
pieces and at most 100 mm leftover, and minimizes raw-pipe plus pattern
frequency surcharge cost.

This environment keeps that core and expands it into a realistic daily pipe
retailer planning problem with:

- nine customer pipe sizes with non-round lengths, demands, surplus
  allowances, and finish requirements,
- seven mill lots with slightly different usable lengths, kerf, trim, grade,
  finish certification, costs, availability, and minimum release quantities,
- four saw shifts with different operating minutes, setup limits, and labor
  rates,
- a limited number of active cutting patterns and rank-based administration
  charges for the most-used, second-most-used, and later patterns,
- forbidden same-pipe pairings caused by deburring and thread-protection rules,
- shift service commitments for priority pipe sizes,
- contextual receiving and quality notes that explain operational noise but do
  not replace the listed data rules.

## What To Inspect

Start with:

- `PROBLEM_STATEMENT.md`
- `data/config.json`
- `data/pipe_lots.csv`
- `data/finished_sizes.csv`
- `data/saw_shifts.csv`
- `data/rank_surcharges.csv`
- `data/forbidden_pairings.csv`
- `data/shift_commitments.csv`
- `data/receiving_notes.csv`
- `data/quality_context.csv`

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
row_type,pattern_id,lot_id,shift_id,rank,size_id,quantity
use,P001,LOT_A,DAY,1,,8
cut,P001,LOT_A,DAY,,S287,2
```

`use` rows give the integer number of raw pipes assigned to one pattern. A used
pattern must have exactly one positive `use` row. `cut` rows give the integer
number of finished pieces of a size produced from each raw pipe under that
pattern. Ranks are positive integers and must order used patterns by
nonincreasing pipe count.

## Success Criteria

- Every ID in the solution must appear in the data.
- Finished sizes must meet demand without exceeding the allowed surplus.
- Raw-pipe lot availability and minimum release quantities must be respected.
- Every used pattern must satisfy lot-specific kerf, trim, cut count, remnant,
  grade, finish, and forbidden-pairing rules.
- No more than the configured number of patterns may be active.
- Saw shift minutes and setup limits must be respected.
- Shift service commitments must be met.
- Frequency ranks must be unique, contiguous, and sorted by pattern usage.
- The submitted plan should minimize total cutting cost, including raw pipes,
  saw labor minutes, rank surcharges, and surplus penalties.

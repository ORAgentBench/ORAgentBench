# NorthLine Steel Pipe Cutting Plan

You are an optimization agent helping NorthLine Steel prepare a daily cutting
plan for customer pipe orders.

NorthLine Steel purchases raw pipe from several mill lots and cuts those raw
pipes into finished customer lengths during a daily production window. The mill
lots differ in usable pipe length, kerf loss, trim allowance, grade, finish
certification, raw-pipe cost, available quantity, and minimum release quantity.

The planning team must decide which cutting patterns to use, how many raw pipes
are assigned to each pattern, which mill lot and saw shift each pattern uses,
and how the active patterns are ranked by usage frequency.

A cutting pattern describes the finished pipe pieces produced from one raw pipe
of a specific lot during a specific saw shift. The plan should satisfy customer
orders, avoid excessive surplus, respect raw-pipe availability, and follow all
technical and operating rules from the data files.

The cost to minimize includes raw-pipe cost, saw labor time for production and
setup, administration surcharges based on pattern frequency rank, and penalties
for any accepted surplus pieces.

Before writing solver code, first produce a mathematical model in
`submissions/model.md`. The model should describe the raw pipe lots, saw shifts,
finished sizes, feasible cutting patterns, pattern frequency ranks, parameters,
decision variables, objective, and all feasibility rules used in the plan.

## Business Setting

NorthLine Steel is planning a daily cutting operation for a pipe retailer. The
orders include multiple finished pipe sizes with non-round lengths, demand
quantities, surplus allowances, and finish requirements.

The available raw-pipe supply comes from several mill lots. Each lot may have a
different usable length, material grade, finish certification, cutting loss,
trim allowance, cost, availability, and release minimum. These lot differences
affect which finished sizes can be cut and how much waste or surplus is created.

The saw operation is organized into several shifts. Each shift has its own
available operating minutes, setup limits, and labor rate. Some priority sizes
also have shift-level service commitments, so the plan must not only meet total
demand but also place enough production into required shifts.

The plan may use only a limited number of active cutting patterns. Used patterns
must be ranked by how many raw pipes use them, and rank-based administration
charges apply to the most-used, second-most-used, and later patterns.

The cutting plan must also respect practical shop-floor rules. These include
limits on the number of cuts per raw pipe, kerf and trim loss, maximum remnant
length, grade and finish eligibility, forbidden same-pipe length pairings, saw
shift capacity, setup counts, and pattern-count limits.

Contextual receiving and quality notes may help explain the data, but the
binding requirements are the numerical rules in the listed data tables.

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

## Planning Logic

Each finished size must be produced in enough quantity to satisfy customer
demand, while any extra production must remain within the allowed surplus for
that size.

Each raw-pipe lot can be used only up to its available quantity. If a lot is
released for use, its minimum release quantity must also be respected.

Every active cutting pattern must be technically feasible for the selected lot
and shift. The pieces assigned to a pattern must fit within the lot's usable
pipe length after accounting for kerf loss and trim requirements. The pattern
must also satisfy the lot-specific limits on cut count, remnant, grade, finish,
and forbidden same-pipe pairings.

Only a limited number of patterns may be active. Each used pattern must be
assigned a unique frequency rank. Ranks must be contiguous and ordered so that
higher-ranked patterns have at least as much raw-pipe usage as lower-ranked
patterns.

Saw shifts have limited production time and setup capacity. The cutting plan
must keep each shift within its available minutes and setup limits. Any shift
service commitments for priority finished sizes must also be met.

The final plan should minimize total cutting cost, including raw-pipe usage,
saw labor minutes, setup time, rank surcharges, and surplus penalties.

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



# Second-Life Battery Pack Assembly

A circular-energy workshop is assembling second-life battery packs from
screened EV cell lots. Pack orders differ by use case, pack family, chemistry,
requested pack count, cells per pack, quality thresholds, revenue, and minimum
fill commitment. Cell lots differ by chemistry, available cells, state of
health, safety score, acquisition cost, and warranty risk. Assembly lines can
support only certain pack families and require a setup before producing that
family.

Build a feasible, high-margin assembly plan from the public data files. The
plan should choose line-family setups and integer pack builds by line, order,
and compatible cell lot.

## Planning Rules

Setup rows activate an assembly line for a pack family. A line may build packs
for an order only if the line is eligible for that order's family and the
corresponding line-family setup is active. Setups consume line hours and incur
the setup cost listed in `data/line_family_eligibility.csv`.

Build rows assign integer pack quantities to a line, order, and cell lot. The
order-lot pair must appear in `data/lot_order_compatibility.csv`; those rows
also give the maximum packs that can be built from that lot for the order, the
per-pack testing cost, and the line-hour multiplier.

Each built pack consumes the order's listed cells per pack from the selected
cell lot. Total cells used from a lot may not exceed its available cells. The
weighted average state of health and weighted average safety score of the lots
used for an order must meet that order's minimum thresholds.

The total packs built for an order may not exceed its requested pack count and
must meet at least its minimum fill-rate commitment. Build quantities must be
integer.

Each line has a limited number of available hours. Line hours include setup
hours plus pack build hours, where build hours depend on the line-family base
hours per pack and the order-lot testing multiplier.

The objective is to maximize contribution margin. Revenue comes from built
packs. Costs include cell acquisition, assembly line variable hours, setup
costs, order-lot testing costs, and warranty-risk adjustment. The warranty-risk
adjustment is the `warranty_risk_cost_scale` in `data/config.json` multiplied
by the lot's `warranty_factor` for each built pack.

## Data Files

- `data/config.json`: feasibility tolerance, integer tolerance, and warranty
  risk cost scale.
- `data/assembly_lines.csv`: line types, available hours, and variable cost
  per assembly hour.
- `data/pack_orders.csv`: order family, chemistry, requested packs, cells per
  pack, minimum quality thresholds, revenue, and fill commitment.
- `data/cell_lots.csv`: screened lot chemistry, available cells, state of
  health, safety score, cell cost, and warranty factor.
- `data/line_family_eligibility.csv`: eligible line-family combinations, setup
  hours, setup cost, and base hours per pack.
- `data/lot_order_compatibility.csv`: compatible order-lot pairs, pack limits,
  test cost, and build-hour multiplier.

## Required Output

Create these files under `submissions/`:

- `model.md`: a clear mathematical or algorithmic model of the planning
  interpretation.
- `solve.py`: a runnable script that builds the plan from the public files.
- `solution.csv`: the submitted plan.
- `solve_log.md`: commands run, solve status, profit or cost summary, and
  validation checks.

Use exactly the schema in `submissions/solution_template.csv`:

```csv
row_type,line_id,order_id,lot_id,value
```

Allowed `row_type` values are:

- `setup`: activates a line for a pack family. Fill `line_id`; put the pack
  family in `order_id`; leave `lot_id` blank. Values must be binary.
- `build`: builds packs on a line for an order from a cell lot. Fill `line_id`,
  `order_id`, and `lot_id`. Values must be nonnegative integers.

Omit zero rows or include them with value `0`; the evaluator aggregates rows by
their valid dimensions.

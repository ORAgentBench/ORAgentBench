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
for an order only if that family is allowed on the line and the corresponding
line-family setup is active. Setups consume line capacity and incur the fixed
changeover cost published for that combination.

Build rows assign integer pack quantities to a line, order, and cell lot. The
order-lot pair must be one of the approved pairings in the public compatibility
table. Each approved pairing also carries its own production cap, testing
burden, and timing adjustment.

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
costs, order-lot testing costs, and a warranty-risk adjustment. For each built
pack, this adjustment applies the workshop's risk-cost policy to the selected
lot's warranty risk.

## Data Files

- `data/config.json`: solver tolerances and workshop warranty-risk policy
  settings.
- `data/assembly_lines.csv`: assembly-line identities, capacity, and operating
  economics.
- `data/pack_orders.csv`: customer demand, chemistry, quality targets, revenue,
  and fill commitments.
- `data/cell_lots.csv`: screened cell-lot inventory, quality, acquisition cost,
  and warranty-risk information.
- `data/line_family_eligibility.csv`: which line-family combinations are
  available and the corresponding setup and production characteristics.
- `data/lot_order_compatibility.csv`: approved lot-order pairings and their
  associated production limits, testing burden, and timing adjustments.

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

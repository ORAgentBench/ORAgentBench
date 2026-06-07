# Second-Life Battery Pack Assembly

A circular-energy workshop is assembling second-life battery packs from screened EV cell lots. Orders differ by pack family, chemistry, requested packs, cells per pack, quality thresholds, revenue, and fill commitment. Cell lots differ by chemistry, available cells, state of health, safety score, acquisition cost, and warranty risk. Assembly lines support only certain pack families and require a setup before producing a family.

Choose line setups and how many packs of each order to build from compatible cell lots. The plan should maximize contribution margin while respecting line-hour limits, setup requirements, lot cell availability, order fill commitments, chemistry compatibility, and average quality thresholds for each order.

## Data

- `assembly_lines.csv`: line capabilities, hours, and operating cost.
- `pack_orders.csv`: order family, chemistry, demand, quality thresholds, revenue, and fill commitment.
- `cell_lots.csv`: screened cell-lot quantity, quality, safety, cell cost, and warranty factor.
- `line_family_eligibility.csv`: line-family setup burden and base processing time.
- `lot_order_compatibility.csv`: feasible lot-order pairs with lot-specific pack limits and testing burden.
- `config.json`: feasibility and integrality tolerances.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,line_id,order_id,lot_id,value`.

Use `setup` rows with `order_id` holding the pack family and blank `lot_id`. Use `build` rows for integer packs built on a line for an order from a cell lot. Omit zero-valued rows.

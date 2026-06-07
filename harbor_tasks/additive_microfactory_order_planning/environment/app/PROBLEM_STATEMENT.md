# Additive Microfactory Order Planning

A distributed additive-manufacturing microfactory must decide which near-term customer orders to produce during the current planning horizon. The plan is an aggregate production commitment over the horizon, not a day-by-day machine schedule. Printers differ by technology, available production hours, compatible materials, speed, operating cost, setup burden, and medical certification. Materials are limited to the qualified on-site inventory listed in the data.

Choose which printer-material setups to activate and how many parts of each order to print on each eligible printer. The objective is to maximize contribution profit from shipped parts after printing costs, material consumption including expected scrap, and setup costs. Orders may be split across compatible printers, but production quantities are integer part counts and no order may be produced above its requested quantity.

## Planning Rules

- A printer may produce an order only when the order's required material is listed as eligible for that printer.
- A printer-material setup row is required before any positive production using that printer and material. Setup decisions are binary: either the printer is prepared for that material or it is not.
- Each active setup consumes setup hours and setup cost according to the printer-material eligibility table.
- Production consumes printer hours based on the order's nominal print time and the compatible printer-material speed multiplier.
- Production consumes material based on the order's material requirement per part, adjusted for the scrap rate of the printer-material pair.
- The total setup and production hours assigned to a printer must fit within that printer's available hours.
- The total material consumed from each material must not exceed its qualified inventory.
- Regulated orders may only be produced on medically certified printers.
- Every order has a minimum fill rate. The shipped quantity for that order must be at least that fraction of the requested parts, and no more than the requested parts.
- Profit credits revenue for every produced part and subtracts variable print cost, material cost, and setup cost.

## Data

- `config.json`: planning-horizon context and numerical feasibility tolerances.
- `printers.csv`: printer identifier, cell, technology, available hours, and medical-certification flag.
- `materials.csv`: material family, qualified inventory, and material cost.
- `orders.csv`: customer segment, required material, requested parts, print hours per part, material per part, due-day context, regulated-order flag, revenue, and minimum fill rate.
- `printer_material_eligibility.csv`: compatible printer-material pairs with speed multiplier, variable print cost, setup hours, setup cost, and scrap rate.

## Submission

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
row_type,printer_id,material_id,order_id,value
```

Use `setup` rows to declare active printer-material setups. A setup row must leave `order_id` blank and use value `1`. Use `produce` rows for integer part counts produced for an order on a compatible printer. The `material_id` on a `produce` row must match the order's required material. Omit zero-valued rows.

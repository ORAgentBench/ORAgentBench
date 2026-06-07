# Additive Microfactory Order Planning

A distributed additive-manufacturing cell is deciding how many parts to print for a set of near-term customer orders. This is an aggregate plan for the available planning horizon, not a day-by-day production schedule. Printers support different material families, have limited available hours, and incur a setup burden when a material is run on a printer. Materials are scarce because the plan uses only qualified inventory already on site.

Choose printer-material setups and order quantities. The plan should maximize contribution margin from shipped parts after print-time, material, scrap, and setup costs. Production may be split across compatible printers, but regulated medical or clinical orders require certified printers and high fill rates. Other priority orders also have minimum fill rates, while lower-priority orders may be partially filled if capacity or inventory is better used elsewhere.

## Data

- `config.json`: planning-horizon context and feasibility tolerances.
- `printers.csv`: printer cell, process technology, available hours, and certification status.
- `materials.csv`: material inventory and material cost.
- `orders.csv`: order quantities, material needs, processing intensity, due-day context label, regulated flag, revenue, and binding fill-rate requirement.
- `printer_material_eligibility.csv`: compatible printer-material pairs with speed, variable print cost, setup burden, and scrap rate.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,printer_id,material_id,order_id,value`.

Use `setup` rows with value 1 when a printer is prepared for a material. Use `produce` rows for the number of parts of an order printed on a compatible printer. Omit zero-valued rows.

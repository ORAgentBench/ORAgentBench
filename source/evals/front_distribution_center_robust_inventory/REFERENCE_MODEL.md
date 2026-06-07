# Reference Model

The reference solver uses a compact two-stage stochastic MIP. First-stage integer case variables choose opening stock for each SKU. Scenario recourse variables choose fulfilled basket counts, bounded by demand and by stocked SKU availability. Storage-class volume, total volume, fragile pick-face capacity, SKU bounds, and contractual fill floors are enforced directly.

The objective maximizes scenario-probability-weighted basket contribution minus lost-sales penalties, opening holding cost, and a maximum-scenario priority shortfall penalty.

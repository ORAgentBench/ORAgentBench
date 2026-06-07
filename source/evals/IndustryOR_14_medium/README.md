# IndustryOR_14_medium Hidden Evaluation

This hidden evaluation validates the Metro Bistro five-day protein tray plan.
It checks the public CSV schema, whole service-unit quantities, public
availability rules, daily budget and weight bands, menu variety, station
capacity, weekly ingredient limits, seafood service frequency, plant-protein
frequency, and total protein objective.

Ingredient parameters are assembled from multiple public tables. Supplier,
allergen, and historical-feedback tables are public context only and are not
separate hard constraints.

Use `scripts/solve_reference.py` to generate the reference solution and
`scripts/evaluate_solution.py` to evaluate submitted CSV files.

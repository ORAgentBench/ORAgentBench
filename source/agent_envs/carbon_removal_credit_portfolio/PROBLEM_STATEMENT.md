# Carbon Removal Credit Portfolio

A sustainability procurement desk is assembling verified carbon-removal purchases for several business units. Projects differ by method, region, permanence, verification quality, community co-benefit, available volume, onboarding burden, and minimum contract size. Buyers have target tonnes, budgets, local-region preferences, durability requirements, and concentration limits so that a portfolio is not dominated by one project.

Choose which projects to contract and how many tonnes each buyer receives from eligible projects. The plan should meet buyer targets at minimum adjusted procurement cost while respecting project capacities, contract minimums, buyer budgets, local-region floors, durable-removal floors, and per-buyer concentration caps.

## Data

- `buyers.csv`: buyer targets, budgets, home regions, durability floors, local-region floors, and concentration caps.
- `projects.csv`: project method, region, permanence, capacity, price, onboarding burden, minimum contract size, and quality scores.
- `buyer_project_eligibility.csv`: eligible buyer-project pairs, maximum buyer volume, and preference adjustment.
- `config.json`: durability threshold and feasibility tolerances.

## Submission Schema

Write `/app/submissions/solution.csv` with columns `row_type,buyer_id,project_id,value`.

Use `contract` rows with blank `buyer_id` and value 1 for contracted projects. Use `allocate` rows for tonnes assigned from a contracted project to a buyer. Omit zero-valued rows.

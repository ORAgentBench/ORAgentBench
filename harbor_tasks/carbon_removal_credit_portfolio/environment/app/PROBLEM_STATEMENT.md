# Carbon Removal Credit Portfolio

A sustainability procurement desk is assembling a verified carbon-removal credit portfolio for several business units. Projects differ by removal method, region, permanence, available tonnes, market price, onboarding burden, minimum contract size, verification quality, and community co-benefit. Buyers have tonne targets, procurement budgets, home-region preferences, durability requirements, and concentration limits so that each buyer's allocation is diversified.

Choose which projects to contract and how many tonnes each buyer receives from eligible projects. The plan should satisfy every buyer's target at minimum adjusted procurement cost while respecting project capacity, project contract rules, buyer budgets, local-region floors, durable-removal floors, buyer-project eligibility limits, and per-buyer concentration caps.

## Planning Rules

- A buyer may receive tonnes only from buyer-project pairs listed in `buyer_project_eligibility.csv`.
- A project must have an active contract before any tonnes are allocated from it.
- Contract decisions are binary. If a project is contracted, its total allocated tonnes must meet the project's minimum contract size; total allocation may not exceed available tonnes.
- Each buyer's total allocated tonnes must match its target tonnes.
- Buyer budgets are checked against the unadjusted project purchase price for tonnes allocated to that buyer.
- Durable-removal requirements use the durability threshold in `config.json`. For each buyer, enough of its target must come from projects whose permanence meets or exceeds that threshold.
- Home-region requirements are buyer-specific. For each buyer, enough of its target must come from projects in the buyer's home region.
- Concentration limits are buyer-specific. No buyer may receive more than its allowed share of target tonnes from a single project.
- Buyer-project maximums cap how many tonnes a particular buyer may take from a particular eligible project.
- The procurement objective counts fixed onboarding cost for contracted projects plus tonne purchase cost, reduced by the buyer-project preference adjustment listed in the eligibility table.

## Data

- `buyers.csv`: buyer sector, home region, target tonnes, budget, durable-removal floor, home-region floor, and single-project concentration cap.
- `projects.csv`: project supplier, method, region, permanence, available tonnes, market price, fixed onboarding cost, minimum contract tonnes, verification score, and community score.
- `buyer_project_eligibility.csv`: eligible buyer-project pairs, buyer-specific maximum tonnes, and preference adjustment per tonne.
- `config.json`: durable-removal threshold, cost units, and numerical feasibility tolerance.

## Submission

Write `/app/submissions/model.md`, `/app/submissions/solve.py`, `/app/submissions/solve_log.md`, and `/app/submissions/solution.csv`.

The solution file must use exactly these columns:

```csv
row_type,buyer_id,project_id,value
```

Use `contract` rows for contracted projects. A contract row must leave `buyer_id` blank and use value `1`. Use `allocate` rows for tonnes assigned from a contracted project to a buyer. Allocation values may be fractional tonnes, must be nonnegative, and must use eligible buyer-project pairs. Omit zero-valued rows.

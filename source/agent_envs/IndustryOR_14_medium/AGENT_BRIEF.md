# Agent Brief: Metro Bistro Protein Tray Prep Plan

You are an optimization agent helping Metro Bistro plan five dinner tray menus
and kitchen prep batches for a community meal program.

Before writing or running solver code, first produce a mathematical model in
`submissions/model.md`. At minimum, the model must define:

- service days, ingredients, prep stations, and suppliers,
- all parameters read from the public data files,
- serving, prep, and end-of-day carryover decisions,
- ingredient-use, prep-use, station-open, and supplier-use logic as needed,
- the protein-maximization objective,
- daily budget and tray-weight rules,
- ingredient availability, daily batch, weekly unit, and weekly appearance rules,
- prep-station capacity and station-opening limits,
- allergen cleanout buffers that consume prep-station capacity,
- carryover inventory balances and Friday cleanout,
- supplier weekly order, delivery-day, receiving-window, and dock-capacity rules.
- day-specific menu profile requirements for selected ingredient attributes.

After the model is written, implement and solve it with `PySCIPOpt`. Use SCIP
relative gap `0.0005`.

## Business Setting

Metro Bistro chooses 100 gram service units of proteins and vegetables for each
day, but the kitchen now also decides when food is prepped. Some ingredients can
be carried over for one service cycle; others must be served the day they are
prepared. Daily budgets apply to the prep batches started that day, while tray
weight and variety rules apply to the food served that day.

The kitchen has limited prep-station shifts, allergen cleanout procedures, and
supplier contracts with weekly minimums, maximums, delivery-day limits, and
receiving-window limits. These rules make the plan a joint menu, prep,
carryover, sanitation, and procurement scheduling problem rather than a simple
daily ingredient selection problem.

## What To Inspect

Start with `PROBLEM_STATEMENT.md`, then inspect every file under `data/`.

## Required Output

Create:

- `submissions/solution.csv`
- `submissions/model.md`
- `submissions/solve_log.md`

Your `solution.csv` must use this exact schema:

```csv
variable,day,ingredient,quantity
```

Allowed variables are:

- `serving`: 100 gram units served on that day's tray.
- `prep`: 100 gram units prepared or received for that ingredient on that day.
- `carryover`: end-of-day prepared units held for a later service day.

Quantities must be whole numbers. Rows with zero quantities are allowed but not
required.

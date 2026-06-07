# Problem Statement
You are an optimization agent helping Metro Bistro plan five dinner tray menus
and kitchen prep batches for a community meal program.

## Industrial Context

Metro Bistro prepares dinner trays for a community meal program from Monday
through Friday. The kitchen must design balanced daily menus, schedule ingredient
prep and receiving, manage short-term prepared inventory, and coordinate supplier
activity while respecting kitchen capacity and service requirements.

Food quantities are measured in 100 gram service units. For each day and
ingredient, the planner decides:

- how many units are served on that day's tray,
- how many units are prepared or received that day,
- how many prepared units are carried at the end of the day for later service.

The goal is to create a feasible five-day menu and prep plan that maximizes the
total protein grams served across all dinner trays.


## Data Dictionary

`data/config.json` gives solver tolerance, weekly budget, menu-variety
requirements, seafood and plant-protein day rules, maximum active prep stations
per day, and the required solution schema.

`data/days.csv` gives day order, daily prep budget, and tray weight range.

`data/ingredient_catalog.csv`, `data/ingredient_nutrition.csv`,
`data/ingredient_costs.csv`, `data/ingredient_limits.csv`, and
`data/prep_station_assignments.csv` describe each ingredient, its protein,
prep cost, daily and weekly limits, and prep station.

`data/prep_lifecycle.csv` identifies which ingredients may be carried over and
the maximum end-of-day carryover units.

`data/day_ingredient_overrides.csv` can forbid or tighten ingredient use on
specific days.

`data/day_menu_profile_requirements.csv` gives day-specific menu profile rules.
Each row references an ingredient-catalog attribute and value, then sets a
minimum or maximum number of service units that must come from matching
ingredients on that day.

`data/prep_capacity.csv` gives station capacity by day. `data/prep_shift_rules.csv`
adds minimum open-station loads. `data/allergen_notes.csv` and
`data/allergen_cleaning_rules.csv` identify major-allergen prep families whose
station cleanout buffers consume station capacity. The daily maximum number of
open stations is stored in `config.json`.

`data/supplier_catalog.csv` maps ingredients to suppliers. `data/supplier_contracts.csv`
sets supplier weekly minimum order quantities, maximum weekly quantities, and
maximum delivery/prep days if the supplier is used.
`data/supplier_receiving_windows.csv` and `data/receiving_capacity.csv` give
day-specific supplier receiving windows, per-supplier day limits, and
storage-zone dock capacity.

Context tables such as `historical_menu_feedback.csv` support operational
interpretation but are not hidden constraints.

## Business Rules

Each served menu must fit the daily tray-weight range and include enough protein
types, vegetable types, green vegetables, and warm-color vegetables. No single
protein ingredient may dominate the tray.

Daily prep batches must respect ingredient availability, day-specific
overrides, batch minimums, ingredient maximums, prep-station capacities, and
the daily limit on how many prep stations are opened. If a station is opened,
it must carry at least the minimum load in `prep_shift_rules.csv`. When a
major-allergen family is prepped on a station with a cleanout rule, the listed
cleanout buffer also consumes that station's daily capacity.

Prepared inventory must balance across days. Monday begins with no prepared
carryover. End-of-day carryover equals previous carryover plus prep minus
servings. Some ingredients may not be carried over at all, and all Friday
carryover must be zero.

Weekly ingredient service limits, weekly appearance-day limits, seafood-day
requirements, plant-protein-day requirements, and day-specific menu profile
requirements must be satisfied. Supplier contract rules apply to weekly prep
quantities inferred from each ingredient's supplier. Prep quantities also imply
supplier receiving on that day, so they must fit the public receiving windows,
per-supplier day maximums, and storage-zone dock capacities.

Submit the highest-protein feasible five-day menu and prep plan using the
required CSV schema.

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

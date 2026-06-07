# Problem Statement

You are an optimization agent helping Metro Bistro plan five dinner tray menus
and kitchen prep batches for a community meal program.

## Industrial Context

Metro Bistro prepares dinner trays for a community meal program from Monday
through Friday. The kitchen must design nutritious daily menus, schedule prep
batches, manage short-term prepared inventory, coordinate supplier receiving,
and respect kitchen capacity limits.

Food quantities are measured in 100 gram service units. For each day and
ingredient, the planner decides how many units are served on the tray, how many
units are prepared or received, and how many prepared units are carried at the
end of the day for later use.

The plan should create feasible five-day menus that meet daily meal composition
requirements, use available prep capacity responsibly, follow supplier and
receiving constraints, and maximize the total protein grams served across all
menus.

## Objective Definition

The objective is to maximize total protein served over the five-day planning
horizon.

Protein contribution comes from the ingredients served on each daily dinner
tray. Prep, sourcing, budget, capacity, carryover, supplier, and menu-variety
rules limit which combinations of ingredients can be used and how much can be
served.

## Data Dictionary

`data/config.json` provides solver tolerance, weekly budget, menu-variety
requirements, seafood and plant-protein day rules, the daily limit on active
prep stations, and the required solution schema.

`data/days.csv` defines the Monday-through-Friday planning calendar, daily prep
budget, and acceptable tray-weight range.

`data/ingredient_catalog.csv`, `data/ingredient_nutrition.csv`,
`data/ingredient_costs.csv`, `data/ingredient_limits.csv`, and
`data/prep_station_assignments.csv` describe the available ingredients, their
nutrition values, prep costs, daily and weekly usage limits, and assigned prep
stations.

`data/prep_lifecycle.csv` identifies which ingredients may be carried over from
one day to a later day and gives the maximum allowed end-of-day carryover.

`data/day_ingredient_overrides.csv` provides day-specific ingredient
restrictions, including cases where an ingredient is forbidden or has a tighter
usage limit on a particular day.

`data/prep_capacity.csv` gives daily prep capacity by station.
`data/prep_shift_rules.csv` gives minimum load requirements for stations that
are opened. `data/allergen_notes.csv` and `data/allergen_cleaning_rules.csv`
identify major-allergen prep families and the cleanout buffers that consume
station capacity when those allergen families are prepped.

`data/supplier_catalog.csv` maps ingredients to suppliers.
`data/supplier_contracts.csv` defines supplier-level weekly minimums, weekly
maximums, and limits on the number of delivery or prep days if a supplier is
used.

`data/supplier_receiving_windows.csv` and `data/receiving_capacity.csv` describe
which suppliers may be received on which days, the maximum daily receiving
volume by supplier, and storage-zone dock capacity.

Context tables such as `historical_menu_feedback.csv` support operational
interpretation but do not introduce hidden feasibility rules.

## Business Rules

Each daily dinner tray must stay within the required tray-weight range. The menu
must include enough variety across protein types, vegetable types, green
vegetables, and warm-color vegetables. No single protein ingredient may dominate
the tray.

Daily prep must respect ingredient availability, ingredient-specific limits,
day-specific overrides, batch minimums, and prep-station capacity. A prep
station can be used only within its available daily capacity, and the number of
open stations on a day cannot exceed the configured daily limit.

If a prep station is opened, it must carry at least its required minimum load.
When a major-allergen ingredient family is prepped on a station with a cleanout
rule, the required cleanout buffer consumes part of that station’s daily
capacity.

Prepared inventory is tracked across days. Monday begins with no prepared
carryover. At the end of each day, carryover reflects previous carryover plus
that day’s prep or receiving, minus that day’s servings. Some ingredients cannot
be carried over at all, and all prepared carryover must be cleared by the end of
Friday.

The weekly plan must satisfy ingredient-level service limits, limits on the
number of days an ingredient may appear, seafood-day requirements, and
plant-protein-day requirements.

Supplier rules apply to the weekly prep quantities associated with each
supplier’s ingredients. If a supplier is used, its weekly minimum and maximum
order requirements must be respected, along with any limit on the number of
delivery or prep days.

Prep quantities imply supplier receiving activity on the same day. Receiving
must fit the allowed supplier receiving windows, per-supplier daily maximums,
and storage-zone dock capacities.

The final submission should provide the highest-protein feasible five-day menu
and kitchen prep plan using the required CSV schema.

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

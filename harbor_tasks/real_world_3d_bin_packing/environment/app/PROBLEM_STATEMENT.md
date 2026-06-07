# Problem Statement
You are an optimization modeling agent working on a real-world oriented
three-dimensional bin packing benchmark. Your task is to inspect the local
files, understand the loading instructions, and submit a feasible packing plan

## Background

There are two identical bins of size 900 x 900 x 900. The 38 physical cases are
expanded in `data/cases.csv` from the 10 item categories in `data/items.csv`.
Each case may be rotated into any of the six axis-aligned orientations.

The packing must be physically feasible: each case must be inside exactly one
bin and cases in the same bin must not overlap. Each bin has a maximum total
weight of 800. Additional rules from the paper require certain item categories
to be colocated, certain categories to be separated, and non-heavy categories to
be above heavy categories when they share a bin.

The warehouse team also added practical loading rules: upper cases need enough
support underneath, fragile or weak cargo must not be crushed, and the driver
must be able to unload earlier stops before later stops without digging through
the load.

## Business Goal

Pack all cases into the available bins while satisfying physical and
operational restrictions. Among feasible packings, prefer fewer used bins,
lower packed height, and better load balance around the target center of mass.

The checker gives the best score to packings that use fewer bins first. When
two packings use the same number of bins, it prefers lower stacks and better
weight balance around the published center-of-mass target. The center-of-mass
target is used for scoring and comparison, not as an absolute pass/fail rule,
because the source article gives a target point but not a tolerance.

## Packing Rules

1. Every case in `data/cases.csv` must be assigned to exactly one bin listed in
   `data/bins.csv`.

2. Coordinates are local to the assigned bin. A submitted case must start
   inside the bin, use nonnegative coordinates and sizes, and remain fully
   inside the bin after its chosen orientation is applied.

3. Cases are cuboids whose sides remain parallel to bin axes. A case may be
   rotated into any of the six axis-aligned permutations of its original
   `(length, width, height)`.

4. Any two cases in the same bin must be non-overlapping. They may touch faces
   or edges, but they cannot occupy the same physical space.

5. The total weight assigned to each bin must not exceed `max_weight` in
   `data/bins.csv`.

6. A positive-affinity row in `data/affinities.csv` means all physical cases of
   those two item categories must be stored in the same bin. In this instance,
   item 0 must be colocated with item 3 and item 8.

7. An incompatibility row in `data/affinities.csv` means no bin may contain both
   item categories. In this instance, item 7 is incompatible with item 9.

8. A row in `data/relative_positions.csv` with `relation_code = 6` means the
   first item category must be above the second item category whenever two
   physical cases from those categories share a bin. In this instance, item
   categories 0 and 7 are the heavy categories; the listed non-heavy categories
   must be placed above them when colocated.

## Warehouse Handling Notes

The warehouse supervisor added three practical rules that are easy to say but
easy to miss if you only think about "does the box fit".

### Keep the stack stable

If a case is sitting on the floor, that is fine. If it is not on the floor, it
should not be hanging out over empty space. When someone looks straight down
from above, at least the share listed in `data/handling_rules.csv` of that
case's bottom face should have other cargo underneath it in the same bin. The
default is 60%. It does not have to be one single box underneath; several boxes
below it can jointly count as support.

### Do not crush fragile or weak cargo

Some item categories are marked fragile in `data/handling_rules.csv`. Nothing
should be placed over a fragile case in the same vertical footprint. Other
categories are not fragile, but still have a maximum amount of cargo they are
allowed to carry above them. Use the `max_stack_load` value as the supervisor's
limit for how much weight may sit over that item category.

### Load in the order the driver unloads

The truck is unloaded from the high-y side of each bin. The delivery stops are
listed in `data/delivery_stops.csv`, and each case's stop is listed in
`data/case_destinations.csv`.

The driver should not need to move a later-stop case out of the way to reach an
earlier-stop case. In plain terms: if a case is needed earlier, do not place a
case for a later stop between it and the unloading door when those two cases
occupy the same left-right and up-down space. Cases for the same stop may be
grouped together.

## Data Dictionary

`data/config.json`

- `instance_id`: source benchmark instance.
- `num_bins`: number of bins available.
- `bin_dimensions`: bin length, width, and height.
- `max_bin_weight`: weight capacity of each bin.
- `center_of_mass_target`: load-balancing target.
- `orientation_policy`: allowed rotations.
- `objective`: checker scoring settings.

`data/bins.csv`

- `bin_id`: bin identifier.
- `length`, `width`, `height`: dimensions of each bin.
- `max_weight`: maximum total weight for assigned cases.
- `center_of_mass_target_x`, `center_of_mass_target_y`: load-balancing target.

`data/items.csv`

- `item_id`: item category ID from the paper.
- `quantity`: number of physical cases in this category.
- `length`, `width`, `height`, `weight`: category dimensions and weight.

`data/cases.csv`

- `case_id`: expanded physical case identifier used in submissions.
- `item_id`: source category.
- `length`, `width`, `height`, `weight`: original case dimensions and weight.

`data/affinities.csv`

- `rule_type = positive`: the listed categories must be in the same bin.
- `rule_type = incompatible`: the listed categories cannot share a bin.

`data/relative_positions.csv`

- `relation_code = 6`: first listed category must be above the second listed
  category when they share a bin.

`data/handling_rules.csv`

- `fragile`: whether the item category may have anything above it.
- `max_stack_load`: maximum weight allowed above a case of this item category.
- `min_support_coverage`: minimum share of the bottom footprint that should
  have cargo underneath when the case is not on the floor.
- `handling_note`: plain-language note from the warehouse team.

`data/delivery_stops.csv`

- `stop_id`: delivery stop.
- `unload_sequence`: lower numbers are unloaded first.
- `door_side`: side used by the driver to unload the bin.

`data/case_destinations.csv`

- `case_id`: physical case.
- `stop_id`: delivery stop for that case.
- `customer_note`: plain-language delivery note.

## Expected Work

Before submitting, write down how you understood the packing job in
`submissions/model.md`, the goal is to show
that you understood the customer's loading requirements before producing a
coordinate plan. Then produce `submissions/solution.csv`.

The final `submissions/solution.csv` must be checkable without depending on
your solver state.

## Required Output

Create `submissions/solution.csv` with exactly these columns:

```csv
case_id,item_id,bin_id,x,y,z,x_size,y_size,z_size
```

Each row gives the local placement of one physical case in its selected bin.
The three submitted size fields must match one allowed rotation of that case's
original length, width, and height.

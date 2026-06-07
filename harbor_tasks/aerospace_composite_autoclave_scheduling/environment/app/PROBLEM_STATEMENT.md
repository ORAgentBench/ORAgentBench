# Aerospace Composite Autoclave Scheduling

An aerospace composite shop must schedule prepreg parts into autoclave cure cycles over the next four days. Each part has already finished layup or will finish soon; once released from the freezer and layup area, it has a limited out-time before quality risk becomes unacceptable. Autoclaves are expensive bottleneck machines, and the shop wants a feasible, high-quality cure plan that protects due dates while avoiding unnecessary peak-power, cleanup, cooling-lane, and inspection exposure.

## Planning Goal

Create autoclave batches and place every part in exactly one batch. Each batch uses a single autoclave and a single cure recipe. A batch may contain multiple parts if they share that recipe, respect recipe-level mix limits, and all fit inside the autoclave chamber. The objective is to minimize total operating cost, including weighted lateness, electricity cost, resin-family cleanup exposure, post-cure inspection congestion, and a soft penalty for using too much of a part's allowable out-time.

Plan a four-day cure schedule for an aerospace composite shop. Inspect every table under `data/`, write your model explanation to `submissions/model.md`, implement your solver in `submissions/solve.py`, write the schedule to `submissions/solution.json`, and summarize the run in `submissions/solve_log.md`.


## Hard Operating Rules

- Every part in `parts.csv` must be scheduled exactly once.
- A part may not start curing before its `release_min`, and it may not wait beyond its `release_min + max_out_time_min`.
- A batch can include only parts with the same `recipe_id` as the batch.
- The chosen autoclave must be eligible for that recipe in `autoclave_recipe_eligibility.csv`.
- Part thickness and ultra-uniform requirements must be compatible with the chosen autoclave eligibility row.
- Part rectangles must be placed inside the autoclave chamber without overlap. Use the submitted `rotated` flag only when the part allows rotation.
- The total vacuum-port and thermocouple demand in a batch may not exceed the chosen autoclave's limits.
- Vacuum-port demand must also fit the left and right manifold limits in `vacuum_manifold_limits.csv`, based on where each part is placed in the chamber.
- Each batch must respect the recipe-specific batch limits in `recipe_batch_rules.csv`, including part count, chamber-area utilization, program mixing, and coupon-panel load.
- Autoclave batches may not overlap maintenance windows or other batches on the same autoclave.
- When two consecutive batches on the same autoclave use different resin families, enough cleanup time from `setup_times.csv` must separate them.
- Fixture pools are shared across active batches. A part occupies one fixture of its listed type from the beginning to the end of its batch.
- Loading crews are limited by `operator_calendar.csv` during the batch loading window. The loading window starts at the batch start and lasts for the recipe fixed loading time plus its per-part loading time.
- Energy tariff windows may restrict how many autoclaves are actively curing at the same time.
- After unloading, every batch occupies a cooling lane for a recipe- and part-dependent interval. Cooling lane capacity is listed in `cooling_lane_capacity.csv`.
- Batches containing NDT-required parts consume `post_cure_inspection_capacity.csv` capacity immediately after cooling. Inspection time is the recipe fixed NDT time plus the recipe per-inspected-part time, with an added coupon-panel inspection allowance from `config.json` for each coupon panel in the batch.
- Parts with `preferred_zone = edge` should touch a chamber edge; parts with `preferred_zone = center` should be placed away from all chamber edges.
- Each program in `program_commitments.csv` must have at least the listed fraction of its parts completed by that program's commitment time.

## Data Dictionary

- `config.json`: planning horizon, objective weights, coupon-panel inspection allowance, and units.
- `parts.csv`: part dimensions, cure recipe, fixture type, release time, out-time limit, due time, priority weight, port demands, NDT/coupon/cooling attributes, and placement preference.
- `autoclaves.csv`: chamber dimensions, port capacities, energy draw, and loading crew skill.
- `recipes.csv`: cure duration, loading/unloading time, resin family, and energy multiplier.
- `autoclave_recipe_eligibility.csv`: recipe eligibility, processing multiplier, thickness limit, and ultra-uniform capability by autoclave.
- `recipe_batch_rules.csv`: recipe-level batch size, usable chamber-area, program mixing, coupon, cooling, and inspection rules.
- `vacuum_manifold_limits.csv`: side-specific vacuum manifold capacities by autoclave.
- `fixtures.csv`: shared fixture-pool capacities.
- `setup_times.csv`: resin-family cleanup time required between consecutive batches on the same autoclave.
- `maintenance_windows.csv`: unavailable intervals for each autoclave.
- `operator_calendar.csv`: loading-crew capacity over time by skill.
- `energy_tariffs.csv`: energy prices and simultaneous active-autoclave limits by time window.
- `cooling_lane_capacity.csv`: cooling-lane capacity after autoclave unload.
- `post_cure_inspection_capacity.csv`: NDT inspection capacity after cooling for batches that contain inspected parts.
- `program_commitments.csv`: family-level service commitments.

## Submission Schema

Write `submissions/solution.json` with this shape:

```json
{
  "batches": [
    {
      "batch_id": "B001",
      "autoclave_id": "AC1",
      "recipe_id": "R_STD_EPOXY",
      "start_min": 125.0,
      "parts": [
        {"part_id": "P001", "x_cm": 0.0, "y_cm": 0.0, "rotated": false}
      ]
    }
  ]
}
```

`start_min` is minutes from Monday 06:00. Coordinates are centimeters from the lower-left corner of the selected autoclave chamber. The evaluator derives each batch's duration from the recipe, selected autoclave, and number/area of included parts; do not submit a separate end time.

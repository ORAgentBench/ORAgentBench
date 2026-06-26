# Aerospace Composite Autoclave Scheduling

An aerospace composite shop must schedule prepreg parts into autoclave cure cycles over the next four days. Each part has already finished layup or will finish soon; once released from the freezer and layup area, it has a limited out-time before quality risk becomes unacceptable. Autoclaves are expensive bottleneck machines, and the shop wants a feasible, high-quality cure plan that protects due dates while avoiding unnecessary peak-power, cleanup, cooling-lane, and inspection exposure.

## Planning Goal

Create autoclave batches and place every part in exactly one batch. Each batch uses a single autoclave and a single cure recipe. A batch may contain multiple parts if they share that recipe, respect recipe-level mix limits, and all fit inside the autoclave chamber. The objective is to minimize total operating cost, including weighted lateness, electricity cost, resin-family cleanup exposure, post-cure inspection congestion, and a soft penalty for using too much of a part's allowable out-time.

Plan a four-day cure schedule for an aerospace composite shop. Inspect every table under `data/`, write your model explanation to `submissions/model.md`, implement your solver in `submissions/solve.py`, write the schedule to `submissions/solution.json`, and summarize the run in `submissions/solve_log.md`.


## Hard Operating Rules

- Every part in the planning packet must be assigned to one and only one cure batch.
- A part cannot enter cure before it has been released by upstream work, and it cannot remain waiting once its out-time allowance is exhausted.
- All parts in a batch must follow the same cure program.
- A selected autoclave must be qualified to run the cure program assigned to that batch.
- Autoclave selection must also respect each part's material thickness and any enhanced uniformity requirement.
- Part rectangles must be placed inside the selected chamber without overlap. A part may be turned only when its manufacturing instructions allow that orientation change.
- A batch cannot require more vacuum service or thermocouple instrumentation than the selected autoclave can provide.
- Vacuum connections must be feasible on the chamber side where each part is placed, not only in aggregate across the whole machine.
- Each cure program has its own batching policy for load size, usable chamber area, cross-program mixing, coupon-panel handling, cooling, and inspection; every batch must satisfy the applicable policy.
- Autoclave batches may not overlap machine downtime or another batch already assigned to the same autoclave.
- When consecutive batches on the same autoclave switch resin families, the schedule must leave the required cleanup interval before the next cure begins.
- Fixture pools are shared across active batches. A part occupies one fixture of its required type from the beginning to the end of its batch.
- Loading crews are limited during the entire loading operation for each batch, including both the fixed setup effort and the additional work driven by the parts in that load.
- Power-management rules may limit how many autoclaves can be actively curing during a tariff period.
- After unloading, every batch occupies a cooling lane for its required cooling interval, and the shop's cooling-lane capacity may not be exceeded.
- Batches containing parts that require nondestructive testing consume inspection capacity immediately after cooling for the full required inspection interval, including any extra coupon-panel allowance.
- Parts with edge placement preferences should touch a chamber edge; parts with center placement preferences should be placed away from all chamber edges.
- Each program must meet its stated interim service commitment by completing the required share of its parts before the commitment time.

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

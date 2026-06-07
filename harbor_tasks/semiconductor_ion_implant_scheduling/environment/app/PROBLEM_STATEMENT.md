# Semiconductor Ion Implant Scheduling
Plan a short-horizon production schedule for a semiconductor wafer fab bottleneck area. Read `PROBLEM_STATEMENT.md`, then inspect every table under `data/`. Write your model explanation to `submissions/model.md`, implement your solver in `submissions/solve.py`, write the schedule to `submissions/solution.json`, and summarize the run in `submissions/solve_log.md`.

## Scenario

A wafer fab must schedule lots through a bottleneck ion-implant area, downstream rapid thermal anneal furnaces, and metrology labs over a 60-hour planning horizon. Lots have customer due dates, priority weights, release times, wafer counts, product families, and some hot-lot flags. Several lots return for a trim implant after metrology, so the route is not a simple one-pass flow.

The planning goal is to produce a feasible schedule with low operating cost. Cost increases with late completion, long lot flow time, setup time between recipe families, furnace batch starts, implanter chamber cleans, and missed family-level completion commitments.

## Hard Operating Rules

Every operation listed in `operations.csv` must be processed exactly once, in route order for its lot. A lot cannot start before its release time. The waiting time after each previous operation must respect the listed minimum and maximum queue-time limits when a maximum is provided.

Operations may only run on machines qualified for their recipe in `machine_qualifications.csv`. Machine-specific processing multipliers apply. Machines cannot process, clean, or undergo maintenance at overlapping times, and scheduled work must stay inside the machine availability horizon.

When a machine changes from one setup family to another, the listed setup time must fit between the previous process completion and the next process start. Fixed maintenance windows in `maintenance_windows.csv` are unavailable production time.

Implant machines accumulate chamber load based on wafer count and each operation's risk factor. A clean event on that machine, or a fixed maintenance window, resets the chamber load. If the accumulated load would exceed the machine threshold, a clean event must be placed before more implant work continues.

Furnace operations may be batched when they share a compatible batch group and recipe. A batch must fit within the listed wafer capacity and use a common machine interval. Batching is optional, but inefficient batching can hurt both flow time and operating cost.

Reticle IDs are shared resources. Operations that need the same reticle cannot overlap, and reticle inspection holds in `reticle_calendar.csv` are unavailable.

Operator calendars limit how many operation starts or clean events can be supported at a time for each skill. Process events consume the listed operator skill for the operation's operator-minutes at the beginning of the run. Clean events consume maintenance technician capacity for the clean duration.

After an implant operation and before the following furnace operation, the lot occupies a controlled FOUP buffer zone based on its product family. The buffer-zone capacity calendar must not be exceeded. This is a real fab-style waiting-area constraint; it couples implant timing, furnace batching, and queue-time decisions.

Machine-specific latest-start windows in `operation_machine_expiry.csv` represent recipe approvals and temporary engineering qualifications. If an operation is assigned to that machine, it must begin by the listed latest start time.

## Data Files

- `config.json`: planning horizon and cost weights.
- `lots.csv`: lot release times, due dates, priority weights, hot-lot flags, wafer counts, and route labels.
- `operations.csv`: ordered operations, station type, recipe, setup family, process time, queue-time limits, operator skill, reticle use, batch settings, and chamber load factors.
- `machines.csv`: machine station type, availability, clean thresholds, and clean durations.
- `machine_qualifications.csv`: which machine can run each recipe and the processing multiplier.
- `setup_times.csv`: sequence-dependent setup minutes by station type and setup-family transition.
- `maintenance_windows.csv`: fixed machine downtime.
- `operator_calendar.csv`: technician capacity by skill and time window.
- `reticle_calendar.csv`: reticle availability and inspection holds.
- `operation_machine_expiry.csv`: latest start time for operation-machine assignments.
- `family_commitments.csv`: soft family-level completion targets.
- `family_buffer_zones.csv` and `buffer_capacity.csv`: controlled FOUP buffer-zone mapping and capacity calendar.

## Submission Schema

Write `submissions/solution.json` as:

```json
{
  "events": [
    {
      "event_id": "E001",
      "event_type": "process",
      "operation_id": "L001_OP1",
      "machine_id": "IMP_A1",
      "start_min": 123.4,
      "end_min": 156.7,
      "batch_id": "B001"
    },
    {
      "event_id": "C001",
      "event_type": "clean",
      "machine_id": "IMP_A1",
      "start_min": 520.0,
      "end_min": 566.5,
      "clean_type": "implant_chamber"
    }
  ]
}
```

Use `event_type = "process"` for production operations and `event_type = "clean"` for implanter chamber-clean reservations. Process events need `operation_id`; clean events do not. `batch_id` is required for process events and may be unique for non-batched work.

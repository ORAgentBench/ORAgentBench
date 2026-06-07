# Reference Model

This hidden note documents the compact reference formulation used by
`scripts/solve_reference.py`. It is not part of the public task.

## Sets

- Cases `C`
- Days `D`
- Rooms `R`
- Candidate options `O`, where each option fixes a case, day, room, and
  15-minute start time
- Optional-postpone cases `P`
- Time slots `T` on the same 15-minute grid
- Surgical teams, anesthesia pods, shared equipment pools, and PACU bands

## Option Generation

For each case, day, room, and grid start, the reference code derives:

- room interval including anesthesia, surgical work, emergence, cleaning, reset,
  and terminal-clean extra time when applicable
- surgical-team interval
- two anesthesia-pod attention intervals
- shared-equipment interval
- PACU interval
- robust room end used for scoring

Options are discarded when they violate local calendar, room capability,
clinical timing, team availability, outpatient close, protected-window, or PACU
staffed-band rules.

## Decision Variables

- `x_o` is 1 if candidate option `o` is selected.
- `p_c` is 1 if optional case `c` is postponed.
- Pair-helper binaries are used for each two-case paired group.

## Main Conditions

- Each committed case selects exactly one schedule option.
- Each optional case selects one schedule option or postponement.
- Room, team, anesthesia-pod, shared-equipment, and PACU slot capacities are
  respected.
- Team daily case limits are respected.
- Paired cases select compatible same-day/same-room options and are not
  interrupted by another case.
- Clean cases are not scheduled after a contaminated or isolation case has
  already begun in that room-day.

## Objective

The reference minimizes the evaluator-aligned operational penalty:

- postponement penalty for optional cases
- clinical target-day drift
- preferred-room misses
- overtime and robust overtime risk
- early contaminated work penalty to encourage clean-before-contaminated room
  programs

The evaluator adds additional schedule-shape penalties, such as late first case,
avoidable room gaps, and team room switching.


# Instructor Notes

This task is adapted from recent green container-terminal literature on
integrating berth allocation, quay-crane assignment, and on-shore power supply
assignment.

The public task deliberately avoids exposing the time-indexed candidate model.
Agents must discover that start time, berth choice, crane count, and power mode
are interdependent. A pure earliest-berth heuristic is likely to fail because
shore-power commitments, connector outages, tug windows, yard-block load, and
hazardous separation interact across vessels.

Important hidden checks:

- all vessels must appear exactly once with the exact CSV schema;
- service durations must come from `handling_options.csv`;
- yard and crane-interference profiles must use the active phase from
  `handling_stage_patterns.csv`;
- shore-power assignments must satisfy reach, rating, outage, and simultaneous
  use limits plus connector switch buffers;
- crane capacity is checked both globally and by local crane pool;
- adjacent berth crane interference and high-crane reposition buffers are
  checked separately from aggregate crane capacity;
- service commitments combine shore-power counts with total delay hours.

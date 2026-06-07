# Reference Model

The reference model uses integer variables for each day-template combination.
Each variable counts how many staff are assigned to that shift template on that
day. The model builds a coverage matrix from template start periods, durations,
and role-skill contributions.

Constraints enforce:

- derived total and skill coverage for every day and period,
- template availability and day-type caps through variable upper bounds,
- handoff-capable staff coverage in handoff windows,
- weekly labor budget,
- relief-template share cap.

The objective minimizes total weekly labor cost. This compact template-count
formulation is intentionally much smaller and stronger than a person-by-person
assignment model for this task.

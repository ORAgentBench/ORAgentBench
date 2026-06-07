# Instructor Notes

The task is anchored in recent steelmaking-continuous casting research on SCC
scheduling, oxygen/energy coordination, and temperature-aware objectives. The
data is synthetic but plant-shaped: 48 heats, 8 cast strings, 4 scenarios, 10
machines, 30 ladles, 84 oxygen/energy buckets, 84 secondary-resource buckets,
and non-round release, due, width, weight, supply, price, and maintenance
values.

The strongest modeling traps are:

- treating the scenarios as independent schedules and violating committed
  machine/ladle assignments,
- solving only machine non-overlap while missing cast continuity,
- ignoring the final-refining-to-casting thermal window,
- overlooking secondary crew/lab and ladle preheat bucket resources,
- using a direct monolithic model that cannot find a feasible incumbent quickly.

The intended strong approach is a hybrid method: construct cast-by-cast and
scenario-by-scenario feasible schedules, repair bucket overloads, then improve
timing and machine assignments with local search, rolling horizon MIP, or
large-neighborhood search.

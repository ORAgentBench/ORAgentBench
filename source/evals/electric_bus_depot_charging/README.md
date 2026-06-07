# Electric Bus Depot Charging Eval

Hidden evaluator and reference solver for the `electric_bus_depot_charging`
Harbor task.

The evaluator reads the public depot data, validates a submitted
`solution.csv`, reconstructs block-to-bus assignments and bus energy
trajectories, checks charger, state-of-charge, grid, aisle, and plug-crew rules,
and independently recomputes the objective. The reference solver builds a
time-indexed PySCIPOpt model from the same public data and writes the public
submission schema.

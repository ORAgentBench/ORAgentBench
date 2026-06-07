# Instructor Notes

This task is based on a recent truck-drone-boat humanitarian flood-relief
routing paper. The public benchmark data are synthetic and scale-reduced, but
the retained structure keeps the difficult elements: truck mothership routing,
single-stop drone sorties, multi-stop boat trips, dry/flooded accessibility,
launch-point eligibility, capacity limits, synchronization at truck stops, and
deadline-weighted response quality.

The intended challenge is not only to write a correct formulation. Strong
solutions should recognize that exact routing-plus-dispatch models can be slow
and should use route construction, repair, local search, decomposition, warm
starts, or a hybrid MIP/heuristic strategy.

Public docs intentionally avoid variable definitions, algebraic constraints,
reference objective values, and hidden evaluator mechanics beyond the business
rules needed to solve the task.

# Problem Statement

This is a medium difficulty variant of `IndustryOR_12`. It preserves the same industry
setting and public data-table style as the hard task, while reducing the number
of periods, products, resources, suppliers, or channels.

The planner must produce a feasible and high-quality plan using only the public
tables. All feasibility rules are encoded in the data files and described by
their names and columns. The required output schema is unchanged from the parent
task and is shown in `submissions/solution_template.csv`.

The retained modeling burden is still realistic: multi-period inventory or
backlog state, resource capacities, eligibility or activation rules, and
customer service commitments. The reduced scale is intended to make the task a
modeling-craft benchmark rather than a hard solver-strategy benchmark.

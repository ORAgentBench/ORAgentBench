# Reference Model

The reference model is a stochastic robust site-tier selection and cohort-covering mixed-integer program.

Binary variables choose at most one activation tier per site. Scenario-cohort binary variables indicate whether expected enrollment reaches the scenario-adjusted cohort target. A robust-floor variable is bounded by every scenario's covered weighted cohort value.

The objective maximizes expected covered cohort value plus a weighted worst-scenario value floor, minus scaled startup and monthly costs. Constraints enforce tier eligibility, budgets, FTE and monitoring capacity, country caps, region rules, site conflicts, average quality, cold-chain minimums, inexperienced-site maximums, scenario cohort coverage, and equity coverage floors.

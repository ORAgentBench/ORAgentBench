# Urban Drainage MPC Control Eval

Hidden evaluation for `urban_drainage_mpc_control`.

The evaluator parses `solution.csv`, reconstructs basin storage and delayed
transfer arrivals for each rainfall/tide scenario, checks all public operating
rules, and reports a minimized objective combining expected cost, CVaR-style
tail risk, and district service penalties.

Expected public artifact:

```csv
scenario_id,slot,control_id,volume_ml
```

The reference solver builds a deterministic-equivalent PySCIPOpt model with
nonanticipative locked controls, scenario recourse, delayed storage balance,
pump/gate activity binaries, start budgets, group staffing, rolling duty
limits, tide/treatment limits, district expected-overflow penalties, and CVaR
linearization.

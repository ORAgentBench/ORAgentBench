# Offshore Wind Maintenance Dispatch Eval

Hidden evaluator for the `offshore_wind_maintenance` ORAgentBench task.

The evaluator reads the public dispatch data, validates the single submitted
`solution.csv`, reconstructs route coverage, work-order assignment, weather
route capabilities, vessel capacity, technician pools, spare staging, and
objective terms, then emits structured JSON.

The reference solver uses PySCIPOpt to solve the same public instance and
writes the public submission schema.

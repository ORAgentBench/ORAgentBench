# Reference Model

The reference implementation enumerates feasible 2- and 3-cycles plus
altruistic chains up to length 3 after limiting each donor source to its best
successor arcs. Each candidate structure is copied across feasible surgery
start days, scored with the same robust expected-value function as the
evaluator, and selected through a binary set-packing model with pair,
altruist, hospital-day, surgical-team, courier-lane, region-credit,
lab-capacity, active-chain, and service-floor constraints.

If PySCIPOpt is available the oracle uses SCIP. The source validation can also
run in the user's `or` conda environment. No reference objective is exposed in
the public task.

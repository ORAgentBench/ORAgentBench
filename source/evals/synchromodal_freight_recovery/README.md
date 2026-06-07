# Synchromodal Freight Recovery Evaluation

The hidden evaluator parses `solution.json`, reconstructs the accepted order
set, reserved first-stage paths, and scenario-specific recourse paths, then
checks every public freight-planning rule from the data packet. The score is a
minimization objective with first-stage cost, operator contract charges,
expected disruption cost, specialty-resource overflow cost, and a CVaR-style
tail-risk charge.

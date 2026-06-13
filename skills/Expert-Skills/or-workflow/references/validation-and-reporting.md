# Validation and Delivery

## Contents

1. Match validation to risk
2. Validate feasibility
3. Reconcile the objective
4. Validate serialized output
5. Test behavior and sensitivity
6. Report status and limitations

## 1. Match validation to risk

### Lightweight

- inspect decisions;
- check main constraints;
- recompute the objective;
- confirm solver status.

### Standard

- reload exported output;
- independently check important constraint families;
- reconcile objective components;
- test boundary cases.

### High assurance

- independent validator;
- negative tests;
- scenario/stress testing;
- comparison with historical or baseline decisions;
- reproducible run and versioned data/model;
- operational owner review.

Do not build a full second solver merely to validate a small transparent model.

## 2. Validate feasibility

Validate from the form that will be consumed. Relevant checks may include:

- identifiers and domains;
- assignment or coverage;
- capacity and eligibility;
- balance and conservation;
- state transitions;
- time and sequence;
- activation and logical relationships;
- fixed commitments;
- scenario consistency.

Replay routes, schedules, and inventory trajectories in order when feasibility
depends on history.

## 3. Reconcile the objective

Recompute material components from delivered decisions:

```text
component | model value | recomputed value | difference
```

Check fixed costs, variable costs, penalties, revenue, scenario weights, and
double counting. Use a tolerance appropriate to units and serialization.

## 4. Validate serialized output

For file/API/database delivery:

1. write the output;
2. reload it through the expected parser;
3. check types, precision, keys, and duplicates;
4. rerun feasibility and objective checks;
5. use an external checker when available.

This catches errors that in-memory model checks cannot.

## 5. Test behavior and sensitivity

When the model informs real decisions, test the assumptions that matter:

- capacity or demand changes;
- uncertain costs/times;
- alternative penalties;
- initial state;
- forecast error;
- solver time limit;
- infeasible or extreme inputs.

Negative tests are most valuable for custom validators and reusable systems.
They are optional for low-risk one-off analysis.

## 6. Report status and limitations

Describe status precisely:

- optimal;
- feasible with a reported bound/gap;
- time-limited incumbent;
- heuristic solution without proof;
- infeasible;
- unbounded;
- no solution found.

Deliver the information relevant to the consumer:

- recommended decision or artifact;
- objective and key operational metrics;
- feasibility and quality evidence;
- important assumptions;
- sensitivity and limitations;
- reproducibility instructions when needed.

Do not overstate optimality or certainty. Do not bury a useful recommendation
under solver diagnostics that the decision maker does not need.

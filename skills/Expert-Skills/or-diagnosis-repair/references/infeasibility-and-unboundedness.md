# Infeasibility and Unboundedness

## Contents

1. Confirm the status
2. Establish fast feasibility bounds
3. Use IIS correctly
4. Interpret conflict patterns
5. Test model-code-data alternatives
6. Diagnose unboundedness
7. Repair without changing intent

## 1. Confirm the status

Distinguish:

- infeasible;
- infeasible-or-unbounded;
- timeout with no incumbent;
- interrupted or unknown;
- infeasible only after fixing a candidate solution.

If status is ambiguous, use solver-supported settings or a diagnostic objective
to separate infeasibility from unboundedness. Do not generate a business
conclusion from `no incumbent`.

## 2. Establish fast feasibility bounds

Before reading a large IIS, compute necessary conditions:

- total demand versus total supply;
- demand by region/period versus reachable capacity;
- minimum staffing versus available qualified labor;
- mandatory processing time versus machine horizon;
- route demand versus fleet capacity and reachability;
- lower-bound inventory commitments versus initial stock and replenishment;
- flow crossing a cut versus cut capacity;
- minimum activity implied by policy versus maximum allowed activity.

Passing these conditions does not prove feasibility. Failing one provides a
small, explainable contradiction.

## 3. Use IIS correctly

An IIS is one irreducible conflicting subsystem:

- every included row participates in that subsystem;
- removing one IIS member makes that subsystem feasible;
- a member can be correct while another row or data value is wrong;
- another IIS may exist;
- presolve and formulation can affect the returned IIS.

Group by family and key. Include variable bounds because a fixed or lower-bound
variable can be the actual conflict.

If the IIS is large:

1. inspect dominant families;
2. find repeated entity/period/resource keys;
3. extract a coherent reduced case;
4. regenerate IIS;
5. inspect exact equations only for the reduced conflict.

## 4. Interpret conflict patterns

### Balance plus capacity

Evidence:

- demand/balance equalities and capacity ceilings share keys;
- aggregate or local demand exceeds reachable capacity.

Possible mechanisms:

- genuine shortage;
- unit/period mismatch;
- missing resource or arc after preprocessing;
- incorrect equality where backlog or carryover is intended;
- duplicated demand.

### Eligibility plus mandatory service

Evidence:

- mandatory assignment/coverage and exclusion/eligibility rows;
- no valid resource for one entity.

Test original eligibility data, joins, time overlap, and qualification
conventions before adding an exception.

### State transitions plus boundaries

Evidence:

- inventory, battery, flow, or cumulative state transitions;
- initial/final bounds or fixed values.

Check period zero, transit lag, event order, terminal target, and whether the
same inflow/outflow is counted twice.

### Activation logic

Evidence:

- activity requires `open=1`;
- another rule or bound fixes `open=0`;
- lower bounds force positive activity.

Check implication direction. The intended rule may be `activity -> open`, not
an equivalence.

### Time and sequencing

Evidence:

- precedence, travel/setup duration, windows, and horizon rows;
- a positive cycle in temporal implications.

Replay the smallest cycle using the exact time convention and service/travel
order.

### Big-M

Too-small M can create false infeasibility. Too-large M more often creates weak
relaxations or numerical problems.

Derive the M needed for the exact inactive case. Test the maximum valid
difference from variable bounds; do not multiply all M values arbitrarily.

## 5. Test model-code-data alternatives

For a suspicious rule:

1. Write the intended equation.
2. Print/export the generated row for one failing key.
3. Substitute source data manually.
4. Check units and index membership.
5. Compare with the downstream interpretation.

Classify:

- equation intended, code wrong;
- equation wrong, code faithful;
- both correct, data contradictory;
- model and data feasible in principle, but missing alternative/slack/state;
- requirement set genuinely impossible.

## 6. Diagnose unboundedness

Search for an improving direction:

- positive revenue with unlimited sales/production;
- negative cost with unlimited flow, disposal, borrowing, or inventory;
- missing conservation or resource consumption;
- activity variable not linked to activation/capacity;
- wrong objective sign;
- unrestricted variable used where nonnegative was intended;
- negative-cost circulation;
- terminal value rewarded without a terminal bound.

Useful experiments:

- zero objective: confirms whether constraints alone are feasible;
- temporary family-specific bounds: localizes the improving variables;
- fix activation binaries: tests missing linking;
- inspect a primal ray when the solver interface supports it;
- solve a reduced network and check cycles.

Temporary bounds are probes. Final bounds need physical, contractual, or
economic justification.

## 7. Repair without changing intent

Valid repairs may include:

- correct data unit or duplicate;
- restore a dropped eligible option;
- fix constraint sign, key, or boundary;
- add omitted conservation or activation link;
- derive a valid big-M;
- model allowed shortage/backlog/disposal with explicit cost;
- report genuine operational infeasibility.

After repair, rerun the original case, an adjacent feasible case, and a negative
case that should remain infeasible or bounded.

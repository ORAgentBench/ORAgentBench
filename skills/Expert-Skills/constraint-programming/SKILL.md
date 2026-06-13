---
name: constraint-programming
description: Model and solve discrete-domain feasibility, scheduling, sequencing, allocation, rostering, and logical problems using constraint-programming concepts, global constraints, propagation, search, and executable PySCIPOpt fallback encodings. Use for all-different, no-overlap, cumulative resource, optional interval, table, element, circuit, reservoir, precedence, calendar, and reified constraints, especially when logical scheduling structure dominates continuous linear economics.
---

# Constraint Programming

## Purpose

Use finite domains, propagation, global constraints, and structured search to model difficult combinatorial feasibility and scheduling problems. When a CP engine is unavailable, preserve the CP semantics in an exact PySCIPOpt MIP encoding rather than emitting imports that fail.

Run [scripts/job_shop_fallback.py](scripts/job_shop_fallback.py) for a tested PySCIPOpt job-shop example that exports schedule rows and validates precedence and no-overlap without plotting.

## Runtime boundary

- The ORAgentBench image guarantees PySCIPOpt, not OR-Tools, MiniZinc, CP Optimizer, Gecode, or `python-constraint`.
- Check imports before using a native CP package.
- If a requested CP package is absent, use the mappings in this skill and implement with PySCIPOpt.
- Do not install packages during benchmark solving unless explicitly allowed.
- Do not add Gantt charts, DataFrame styling, or visualization dependencies.
- Distinguish `infeasible` from `unknown/no solution found within the limit`.

## Initial assessment

### Problem structure

- Are variables discrete with finite domains?
- Are most constraints logical, sequencing, compatibility, or resource conflicts?
- Is finding any feasible solution the primary difficulty?
- Are time intervals and optional activities central?
- Are there strong global constraints such as `AllDifferent`, `NoOverlap`, `Cumulative`, `Circuit`, or `Table`?
- Does a linear objective dominate, or is the model mainly feasibility?

### Scale

Record:

- number of variables;
- average and maximum domain size;
- number of operations, resources, shifts, or nodes;
- scheduling horizon and time granularity;
- number of optional activities;
- density of conflict pairs;
- time limit and required proof status.

### Solver choice

Prefer native CP when installed and:

- scheduling intervals and calendars dominate;
- global propagation is important;
- logical constraints have weak MIP relaxations;
- feasibility must be found quickly.

Prefer MIP/PySCIPOpt when:

- linear costs, capacities, and flows dominate;
- dual bounds and optimality gaps matter;
- a compact strong formulation exists;
- continuous quantities are central;
- the runtime lacks a CP solver.

Use a hybrid or decomposition when strategic allocation is linear but operational scheduling is CP-like.

## CP fundamentals

### Variables and domains

A CP variable has a finite domain:

```text
x in {1, 2, 5}
start_job in [earliest, latest]
resource_job in eligible_resources
```

Use the smallest valid domain. Domain reduction before search is often more valuable than custom branching.

### Constraints

Constraints state allowed combinations:

- arithmetic: `x + y <= 10`;
- logical: `present_a -> present_b`;
- global: `AllDifferent(workers)`;
- scheduling: `NoOverlap(intervals)`;
- extensional: `(x,y,z)` belongs to an allowed tuple table.

### Propagation

Propagation removes domain values that cannot participate in a feasible solution. Repeat propagation until no more domains shrink, then branch.

Examples:

- precedence raises an operation's earliest start;
- a deadline lowers predecessor latest starts;
- assigning one value in `AllDifferent` removes it from peers;
- cumulative overload removes impossible start times;
- table constraints remove unsupported values.

### Search

When propagation cannot decide:

1. select a variable or disjunction;
2. choose a value/order;
3. propagate;
4. backtrack on contradiction;
5. continue until feasible or proven infeasible.

Search quality depends heavily on variable/value selection and symmetry handling.

## Modeling workflow

1. Define variables and finite domains.
2. State global constraints in their natural CP form.
3. propagate releases, deadlines, eligibility, and precedence bounds.
4. check whether a native CP solver is available;
5. if not, choose exact PySCIPOpt encodings;
6. name constraints by rule and entity;
7. add objective only after feasibility semantics are correct;
8. solve with a time limit;
9. export assignments or schedule rows;
10. replay every rule independently.

## Global constraints

## AllDifferent

Require all variables to take distinct values.

Applications:

- worker-task assignment;
- machine-position assignment;
- graph coloring;
- sequencing positions.

### Assignment fallback

For item `i`, value `v`, use binary `z_iv`:

```text
sum_v z_iv = 1                         each item gets one value
sum_i z_iv <= 1                        each value used at most once
x_i = sum_v v z_iv
```

Create variables only for allowed item-value pairs. If values must all be used, change the second row to equality.

## NoOverlap

For interval `o`, define start `s_o`, duration `p_o`, and end `e_o = s_o + p_o`.

For conflicting pair `(i,j)`, binary `before_ij`:

```text
s_j >= s_i + p_i + setup_ij - M_ij (1-before_ij)
s_i >= s_j + p_j + setup_ji - M_ji before_ij
```

Use:

```text
M_ij = upper_i + p_i + setup_ij - lower_j
M_ji = upper_j + p_j + setup_ji - lower_i
```

Create pairwise variables only when both operations can use the same unary resource.

## Optional intervals

Use presence binary `present_o`.

Requirements:

- assignment sum equals presence;
- processing/resource constraints activate only if present;
- start/end bounds are linked to presence;
- objective rewards or penalties use presence once;
- precedence involving optional tasks has correct implications.

For alternative resources, create one optional assignment interval per eligible resource and enforce exactly one if the task is required.

## Cumulative

At every time, total demand of active tasks may not exceed capacity.

### Time-indexed fallback

For feasible start times `t`, use binary `x_ot`:

```text
sum_t x_ot = 1
sum_o sum_{tau: tau <= t < tau+p_o} demand_o x_o,tau <= capacity_t
```

Use this when:

- time is discrete;
- the horizon is moderate;
- start windows are narrow;
- exact cumulative capacity is needed.

Filter start variables by release, deadline, calendar, and eligibility.

### Event/order fallback

For long horizons, use start variables and disjunctions for unary resources. For capacity greater than one, consider:

- time-indexed formulation;
- event-based formulation;
- resource-unit assignment plus no-overlap;
- energetic cuts or valid inequalities.

Pairwise overlap checks alone do not model capacity greater than one.

## Element

For `y = values[x]`, with finite index set:

```text
sum_k select_k = 1
x = sum_k k select_k
y = sum_k values_k select_k
```

Restrict selectors to valid indices.

## Table

For allowed tuples `r`:

```text
sum_r choose_r = 1
variable_k = sum_r tuple[r,k] choose_r
```

For a forbidden table, either enumerate allowed tuples or add a no-good constraint for each forbidden tuple when the set is small.

## Circuit

Use arc binaries:

```text
sum_j x_ij = 1             one outgoing arc
sum_i x_ij = 1             one incoming arc
```

Add subtour elimination, order variables, flow, or cut generation. Degree constraints alone create multiple cycles.

For optional nodes, link in/out degree to node presence.

## Reservoir or inventory state

Track level over ordered events or periods:

```text
level_t = level_{t-1} + inflow_t - outflow_t
lower_t <= level_t <= upper_t
```

For event-time reservoirs, ordering events and applying state changes is essential. A row-by-row capacity check without chronological accumulation is insufficient.

## Reified constraints

For implication `b = 1 -> a'x <= rhs`:

- use a solver-native indicator if supported and stable;
- otherwise use `a'x <= rhs + M(1-b)` with a derived M.

For equivalence, model both directions. Do not confuse implication with if-and-only-if.

## Job-shop scheduling

Data:

- each job has an ordered operation sequence;
- each operation uses a machine for a duration;
- a machine handles at most one operation at a time.

Model:

- integer start for each operation;
- precedence within each job;
- no-overlap for operations on the same machine;
- makespan at least each job's final completion;
- minimize makespan.

Strengthening:

- earliest/latest start propagation;
- machine workload lower bound;
- job-chain lower bound;
- symmetry breaking for identical jobs or machines;
- critical-path warm start;
- remove conflict pairs already ordered by precedence.

## Flexible job shop

Each operation chooses an eligible machine.

Use:

- assignment binaries;
- processing duration by chosen machine;
- machine-specific no-overlap active only when both operations select that machine;
- optional outsourcing or rejection only if allowed.

Avoid using the minimum duration across machines independently of assignment.

## Workforce and nurse rostering

Typical variables:

```text
x[nurse, day, shift] in {0,1}
```

Core constraints:

- at most or exactly one shift per nurse-day;
- minimum staffing by day, shift, and skill;
- qualification eligibility;
- maximum consecutive work days;
- minimum rest between incompatible shift transitions;
- total hours or shift-count bounds;
- weekend and fairness rules;
- approved leave and fixed assignments.

Soft preferences:

- undesirable shifts;
- isolated work days;
- weekend imbalance;
- deviation from target workload.

Model soft rules with explicit penalty variables. Keep legal rest and qualification hard.

## Sequence-dependent setup

If setup depends on predecessor and resource:

- include setup in both no-overlap directions;
- ensure predecessor identity is unique;
- consider immediate-predecessor arc variables for sequence-dependent costs;
- avoid charging setup for every ordered pair when only immediate transitions should count.

## Calendars and downtime

Represent:

- unavailable intervals;
- shift boundaries;
- maintenance windows;
- overtime segments;
- resource-specific calendars.

Fallback options:

- forbid time-indexed starts that overlap downtime;
- treat downtime as fixed intervals in no-overlap;
- split availability into allowed windows and select one;
- add overtime variables only for permitted extensions.

## Domain propagation before solving

### Earliest start

Propagate releases and precedence longest paths:

```text
ES_j = max(ES_j, ES_i + duration_i + lag_ij)
```

### Latest start

Propagate backward from deadlines:

```text
LS_i = min(LS_i, LS_j - duration_i - lag_ij)
```

### Eligibility

- delete unavailable resource assignments;
- remove start times crossing downtime;
- remove values violating qualification or capacity;
- detect empty domains immediately.

### Forced choices

Fix a decision when only one domain value remains. Repeat propagation after each fix.

## Search strategies

### Variable selection

Useful choices:

- first-fail: smallest remaining domain;
- highest conflict/activity;
- earliest start or critical operation;
- most constrained resource;
- largest regret between best and second-best value.

### Value selection

- earliest feasible start;
- least-constraining value;
- cheapest assignment;
- incumbent or historical value first;
- resource with most remaining capacity.

### Feasibility-first

When finding any feasible plan is difficult:

1. minimize weighted violation slacks;
2. require zero violation for hard rules;
3. fix or bound the violation objective;
4. optimize cost or quality.

Do not silently soften a hard rule.

## Large neighborhood search

LNS fixes most incumbent decisions and reoptimizes a neighborhood.

Neighborhoods:

- one resource's operations;
- a time window;
- one job family;
- overloaded shifts;
- assignments near a conflict;
- random plus related tasks.

With PySCIPOpt, fix decisions outside the neighborhood and solve the restricted MIP under a short limit. Accept only independently feasible improvements.

## Symmetry breaking

Common symmetries:

- identical machines;
- identical workers;
- interchangeable bins;
- equivalent sequence positions.

Break symmetry with:

- nonincreasing load;
- first-use ordering;
- lexicographic assignment restrictions;
- fixed representative choices;
- ordered opening or activation.

Do not add a symmetry breaker that excludes operationally distinct solutions.

## Hybrid CP-MIP decomposition

Possible structures:

- MIP chooses facilities or assignments; scheduling subproblem checks feasibility.
- Master assigns jobs to resources; CP-like subproblem sequences each resource.
- Benders-style cuts exclude assignment patterns that cannot be scheduled.
- CP/heuristic generates schedules as columns in a set-partitioning master.

Use only when the interface between master and subproblem is explicit and cuts or columns are valid.

## Debugging infeasibility

1. confirm status and time limit;
2. test a tiny instance with known feasibility;
3. check empty domains;
4. inspect releases, deadlines, and horizon;
5. check qualification and eligibility;
6. check workload versus capacity;
7. inspect mandatory optional-task logic;
8. use named constraints and SCIP IIS/conflict tools;
9. add diagnostic slacks only temporarily;
10. map the smallest conflict back to the business rule.

## Performance improvements

- narrow domains;
- remove impossible variables;
- use global-constraint-equivalent strong formulations;
- derive tight M values;
- add redundant but valid bounds;
- warm start with a greedy schedule;
- prioritize critical variables;
- decompose independent resources;
- set realistic time and gap limits;
- avoid pairwise variables for nonconflicting tasks.

## Status handling

- `optimal`: proof and incumbent available.
- `feasible` or time limit with incumbent: report feasible, bound, and gap.
- `infeasible`: only when proven.
- `unknown` or time limit without incumbent: report no solution found, not infeasible.

Read values only when a solution exists.

## Output

Schedule:

```text
job,operation,resource,start,end
```

Roster:

```text
worker,date,shift,skill
```

Report:

- variable/domain counts;
- constraint families;
- objective, bound, gap, and runtime;
- feasibility checks;
- resource utilization;
- soft-rule violations;
- whether native CP or MIP fallback was used.

## Final verification

- Every variable value belongs to its domain.
- Every required entity is assigned exactly once.
- Eligibility and qualification hold.
- Precedence, lag, setup, and travel hold.
- Unary resources do not overlap.
- Cumulative resources respect capacity.
- Calendars and downtime hold.
- Optional presence is consistent.
- State/reservoir transitions are replayed chronologically.
- Objective is recomputed from exported rows.

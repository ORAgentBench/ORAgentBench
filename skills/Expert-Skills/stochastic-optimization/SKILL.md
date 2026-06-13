---
name: stochastic-optimization
description: Formulate, implement, and validate optimization under uncertainty using scenario-based extensive forms, two-stage and multistage stochastic programs, nonanticipativity, chance constraints, sample-average approximation, expected value, CVaR, robust counterparts, scenario trees, and decomposition. Use when demand, supply, travel time, price, capacity, yield, lead time, or disruptions are uncertain and decisions occur before and after information is revealed.
---

# Stochastic Optimization

## Purpose

Choose decisions that remain effective under uncertain outcomes while respecting what is known at each decision time. Model recourse, scenario probabilities, risk attitude, and information structure explicitly.

Run [scripts/two_stage_cvar.py](scripts/two_stage_cvar.py) for a tested PySCIPOpt production-planning example with shared first-stage decisions, scenario recourse, expected cost, and CVaR.

## Runtime boundary

- Use PySCIPOpt for linear and mixed-integer extensive forms.
- Use NumPy and SciPy for sampling, descriptive statistics, quantiles, and distribution calculations.
- Do not use PuLP, PySP, SALib, commercial multi-scenario APIs, or plotting libraries.
- Do not use `scipy.optimize.minimize` as a replacement for a mixed-integer solver.
- Keep scenario generation, optimization, and out-of-sample evaluation separate.

## Initial assessment

### Uncertainty

Identify:

- uncertain parameters;
- units and time granularity;
- marginal distributions or empirical samples;
- correlation and temporal dependence;
- whether uncertainty is aleatory, epistemic, or adversarial;
- rare high-impact events;
- whether probabilities are trusted.

Typical uncertain inputs:

- demand;
- supply availability;
- travel and service time;
- yield and quality;
- energy or commodity price;
- processing duration;
- disruption duration;
- lead time;
- returns and cancellations.

### Decisions and information

For each decision:

- when is it made?
- which observations are available?
- can it be revised?
- what recourse actions exist?
- what commitments are frozen?
- what costs or service consequences follow?

This information timeline determines nonanticipativity.

### Risk preference

Determine whether the objective is:

- risk-neutral expected value;
- expected value plus CVaR;
- worst case;
- chance constrained;
- minimax regret;
- robust under an uncertainty set;
- lexicographic service then cost.

Do not add a risk term without an interpretable parameter.

## Method selection

| Situation | Preferred method |
|---|---|
| Trusted finite scenarios and recourse | Two-stage or multistage stochastic program |
| Service probability requirement | Chance constraint or scenario violation budget |
| Probabilities unreliable, hard protection required | Robust optimization |
| Tail losses matter | Expected value plus CVaR |
| Distribution estimated from samples | Sample-average approximation |
| Sequential state and small state space | Dynamic programming |
| Many separable scenarios | Extensive form first, then Benders/L-shaped if needed |

## Two-stage stochastic programming

First-stage decisions `x` are chosen before uncertainty. Scenario-specific recourse `y_s` is chosen after scenario `s` is revealed.

```text
minimize    c'x + sum_s p_s q_s'y_s
subject to  A x <= b
            W_s y_s >= h_s - T_s x       for every scenario s
            x in X
            y_s in Y_s
```

Requirements:

- probabilities `p_s >= 0`;
- probabilities sum to one;
- `x` is shared across scenarios;
- recourse constraints use scenario data;
- objective weights every scenario recourse term by probability.

## Extensive form

Create:

- one copy of each here-and-now variable;
- one copy of each recourse variable per scenario;
- deterministic first-stage constraints;
- scenario-specific recourse constraints;
- probability-weighted objective terms.

Example structure:

```python
from pyscipopt import Model, quicksum

model = Model("two_stage")
x = {i: model.addVar(vtype="B", name=f"x[{i}]") for i in first_stage_keys}
y = {
    (s, k): model.addVar(lb=0.0, name=f"y[{s},{k}]")
    for s in scenarios
    for k in recourse_keys[s]
}

model.setObjective(
    quicksum(first_stage_cost[i] * x[i] for i in first_stage_keys)
    + quicksum(
        probability[s] * recourse_cost[s, k] * y[s, k]
        for s in scenarios
        for k in recourse_keys[s]
    ),
    "minimize",
)
```

## Nonanticipativity

Nonanticipativity prevents a decision from using future information.

### Shared-variable approach

Use one variable object for decisions made before scenarios diverge. This is best for two-stage models.

### Equality-link approach

For scenario-tree models, create scenario-stage variables and link those with the same observation history:

```text
x_s,t = x_s',t
```

whenever scenarios `s` and `s'` have identical information through stage `t`.

### Common errors

- making all decisions scenario-specific;
- linking decisions even after their histories diverge;
- linking by scenario label instead of information history;
- exporting different here-and-now decisions per scenario;
- forgetting commitments from a previous planning step.

## Scenario trees

A scenario tree contains:

- root state;
- branch stages;
- node probabilities;
- observations on each branch;
- decisions at nodes;
- parent-child state transitions.

Node probability equals the sum of probabilities of descendant leaves. A decision belongs to a node or information set, not independently to each leaf scenario before branching.

For large trees:

- reduce scenarios carefully;
- aggregate similar histories;
- use rolling-horizon replanning;
- use decomposition;
- test whether later stages materially change decisions.

## Scenario generation

### Empirical sampling

Sample full vectors or time series, not each component independently when correlation matters.

### Parametric sampling

Estimate distributions and dependency structure. Use:

- multivariate models;
- copulas when justified;
- block bootstrap for time dependence;
- regime or seasonal conditioning.

### Stress scenarios

Add rare but credible events separately when random sampling would miss them:

- supplier failure;
- extreme demand spike;
- network closure;
- correlated capacity loss;
- long-duration delay.

Assign probabilities only when defensible. Otherwise treat them in robust or stress-test analysis.

## Scenario reduction

Reduce only after preserving:

- probability mass;
- means and important quantiles;
- correlation;
- tail scenarios;
- temporal patterns;
- operational diversity.

Reassign removed probability to representative scenarios. Validate decisions against the unreduced set.

## Expected-value solution

Replace uncertain inputs by their expectations and solve the deterministic model. This is a baseline, not generally a stochastic optimum.

Evaluate the expected-value decision in every scenario. The resulting expected performance is often called `EEV`.

## Wait-and-see solution

Solve each scenario independently with perfect advance knowledge. Its probability-weighted objective is an optimistic benchmark.

For minimization:

```text
wait_and_see <= stochastic_optimum <= expected_result_of_EV_decision
```

subject to consistent definitions and feasibility.

## Value metrics

For minimization:

```text
VSS = EEV - RP
EVPI = RP - WS
```

where:

- `RP`: stochastic recourse problem objective;
- `EEV`: expected performance of expected-value first-stage decisions;
- `WS`: wait-and-see objective.

Both should be nonnegative up to tolerance. Negative values usually indicate inconsistent models or evaluation.

## Chance constraints

A chance constraint requires:

```text
P(g(x, xi) <= 0) >= 1 - epsilon
```

### Analytic reformulation

Use a quantile reformulation only when:

- the distribution is known;
- the expression has a supported form;
- variance and dependence are correctly calculated;
- the resulting deterministic constraint is valid.

For example, a linear normal-demand service constraint may use a normal quantile. This does not generalize to arbitrary discrete or nonlinear models.

### Scenario approximation

For finite scenarios, introduce violation binary `v_s`:

```text
g_s(x) <= M_s v_s
sum_s p_s v_s <= epsilon
v_s in {0,1}
```

Derive each `M_s` from variable bounds and scenario data. This enforces the violation budget on the sampled scenarios.

### Joint versus individual chance constraints

- Individual: each constraint has its own probability requirement.
- Joint: all constraints must hold simultaneously with high probability.

Applying `1-epsilon` independently to many rows does not automatically provide a joint guarantee.

## Sample-average approximation

Approximate expectation with samples:

```text
E[f(x,xi)] approximately (1/N) sum_n f(x,xi_n)
```

Workflow:

1. generate several independent training samples of equal size;
2. solve each SAA model;
3. evaluate all candidate first-stage decisions on one large common validation sample;
4. estimate mean, variance, CVaR, and violation probability;
5. increase `N` until decisions and estimates stabilize.

Use common random numbers when comparing candidates to reduce evaluation noise.

## CVaR

For scenario loss `L_s`, confidence level `alpha`, threshold `eta`, and excess `z_s`:

```text
z_s >= L_s - eta
z_s >= 0
CVaR_alpha = eta + 1/(1-alpha) sum_s p_s z_s
```

PySCIPOpt pattern:

```python
eta = model.addVar(lb=None, ub=None, name="eta")
excess = {
    s: model.addVar(lb=0.0, name=f"excess[{s}]")
    for s in scenarios
}
for s in scenarios:
    model.addCons(excess[s] >= loss[s] - eta)
cvar = eta + quicksum(
    probability[s] * excess[s] for s in scenarios
) / (1.0 - alpha)
```

Objective:

```text
expected_loss + risk_weight * CVaR
```

or constrain CVaR and minimize expected cost. Confirm whether task data uses confidence level `alpha` or tail probability `1-alpha`.

## Other risk measures

### Worst case

Introduce `worst >= L_s` for every scenario and minimize `worst`. This can be conservative.

### Mean absolute deviation

Linearize deviation from expected performance. It is symmetric and does not focus only on the bad tail.

### Semideviation

Penalize only losses above a target or mean.

### Minimax regret

For each scenario compare candidate performance against that scenario's wait-and-see optimum. Requires scenario-specific benchmark values.

## Robust optimization

Use robust optimization when probabilities are unavailable or hard worst-case protection is intended.

### Box uncertainty

Protect against independent worst cases for every coefficient. Simple but often too conservative.

### Budgeted uncertainty

Limit how many coefficients can simultaneously deviate strongly. The budget parameter controls conservatism.

### Scenario robust

Enforce every listed scenario as a hard constraint without probability weighting.

### Distributionally robust optimization

Optimize against the worst distribution in an ambiguity set. Requires a valid ambiguity set and reformulation. Do not call ordinary scenario optimization with CVaR "DRO".

## Multistage stochastic programming

Decisions and uncertainty alternate over stages:

```text
x_1 -> observe xi_1 -> x_2 -> observe xi_2 -> ... -> x_T
```

Model:

- node decisions;
- node state;
- parent-child transitions;
- node or leaf probabilities;
- nonanticipativity through shared nodes;
- terminal conditions.

State variables may include inventory, backlog, cash, asset condition, reservoir level, or vehicle position.

## Dynamic programming

Use when:

- state dimension is small;
- actions and transitions are enumerable;
- stagewise recursion is natural.

Bellman equation:

```text
V_t(state) = min_action {
    immediate_cost + E[V_{t+1}(next_state)]
}
```

For large state spaces use approximate dynamic programming, policy approximation, rolling horizon, or decomposition. Do not discretize many continuous states without assessing explosion.

## Benders and L-shaped decomposition

Use when:

- first-stage variables are limited;
- scenarios separate after fixing first-stage decisions;
- recourse is continuous linear or otherwise supports valid cuts.

Master chooses `x` and approximation `theta`. Scenario subproblems produce:

- feasibility cuts when recourse is infeasible;
- optimality cuts from duals.

Classical L-shaped theory does not directly cover arbitrary integer recourse. Integer recourse needs specialized cuts, logic-based Benders, or a heuristic decomposition.

## Progressive hedging

Progressive hedging separates scenario subproblems and penalizes disagreement in nonanticipative decisions. It is effective for some convex stochastic programs and practical as a heuristic for mixed-integer models.

Do not claim an exact mixed-integer optimum without supporting convergence conditions.

## Rolling-horizon replanning

At each decision epoch:

1. update state and forecasts;
2. regenerate or reweight scenarios;
3. fix already executed decisions;
4. optimize remaining horizon;
5. execute only the immediate decisions;
6. repeat.

Penalize unnecessary plan changes when operational stability matters.

## Out-of-sample validation

For each candidate policy:

- simulate or evaluate on unseen scenarios;
- estimate expected objective;
- estimate standard error;
- estimate CVaR and worst cases;
- estimate service or violation probability;
- check feasibility and recourse availability;
- compare against deterministic and robust baselines.

Do not tune and evaluate on the same scenario set only.

## Sensitivity analysis

Vary:

- scenario count;
- risk weight;
- CVaR confidence;
- chance tolerance;
- uncertainty-set budget;
- recourse penalty;
- correlation assumptions;
- stress scenario weights.

Report whether first-stage decisions are stable.

## Common failure modes

### Missing probability weights

Every expected scenario cost must be multiplied by probability.

### Anticipative decisions

Scenario-specific first-stage decisions exploit future information.

### Incorrect balance

Inventory, backlog, flow, or state equations use the wrong sign or timing.

### Probability errors

Probabilities are negative, duplicated, or do not sum to one.

### CVaR convention error

Confidence and tail probability are reversed.

### Chance-constraint M error

An arbitrary M weakens the model or cuts off feasible solutions.

### Broken correlation

Independent sampling creates impossible combinations or understates tail risk.

### In-sample overclaim

One scenario set is treated as a statistical guarantee.

### Incomplete recourse

Some first-stage decisions make a scenario infeasible when emergency recourse was intended.

### Overconservative robust model

Every coefficient independently reaches its worst value without operational justification.

## Reporting

Provide:

- uncertainty description and data source;
- decision timeline;
- scenario generation and probabilities;
- first-stage and recourse variables;
- nonanticipativity structure;
- risk measure and parameter;
- solve status, objective, bound, and gap;
- expected cost, CVaR, worst scenario, and service level;
- EVPI/VSS when useful;
- out-of-sample results;
- sensitivity and limitations.

## Final checklist

- Probabilities are valid.
- Shared decisions are nonanticipative.
- Recourse is scenario-specific only after observation.
- Scenario costs are probability weighted.
- State transitions use correct timing.
- CVaR or chance constraints use correct conventions.
- Correlations and stress scenarios are represented.
- Exported policy is replayed by scenario.
- Out-of-sample evaluation is separate.
- Stochastic, robust, and distributionally robust claims are labeled correctly.

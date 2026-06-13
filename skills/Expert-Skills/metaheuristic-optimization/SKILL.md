---
name: metaheuristic-optimization
description: Design, implement, tune, and validate constructive heuristics, local search, simulated annealing, tabu search, genetic algorithms, variable-neighborhood search, ant-colony methods, particle-swarm methods, and hybrid matheuristics for large optimization problems. Use when exact MIP is too slow, a high-quality feasible incumbent is needed quickly, the task explicitly requests a metaheuristic, or domain-specific operators can exploit routing, scheduling, packing, assignment, location, or continuous decision structure.
---

# Metaheuristic Optimization

## Purpose

Build high-quality, reproducible heuristic solvers when exact optimization cannot meet the available time or scale. Preserve hard feasibility, exploit problem structure, and measure quality against baselines or bounds instead of presenting an unverified candidate as optimal.

Read [references/implementation-patterns.md](references/implementation-patterns.md) when implementing permutation operators, simulated annealing, tabu memory, multi-start execution, or experiment logging.

## Runtime boundary

- Use the Python standard library, NumPy, SciPy, NetworkX, and PySCIPOpt available in the ORAgentBench image.
- Do not assume `deap`, `pymoo`, `optuna`, `python-tsp`, OR-Tools, Ray, Dask, or Joblib exists.
- Use `scipy.optimize.differential_evolution` only for bounded continuous black-box problems.
- Do not add plotting or visualization code. Log progress as dictionaries and export CSV/JSON when needed.
- Do not call a heuristic solution optimal. Report the best feasible objective, runtime, seed, baseline, and any valid lower or upper bound.

## Initial assessment

Establish the following before choosing an algorithm.

### Problem characteristics

- Identify decisions: routing, sequencing, assignment, location, packing, scheduling, inventory, or continuous control.
- Record instance size, sparsity, horizon, and whether evaluation is expensive.
- Distinguish hard constraints from soft preferences.
- Determine whether variables are permutation, binary, integer, continuous, or mixed.
- Confirm whether one or multiple objectives are required.
- Identify separable costs and constraints that support incremental evaluation.

### Operational requirements

- Define the wall-clock or evaluation budget.
- Determine whether a feasible answer is required within seconds or offline improvement is allowed.
- Check whether the problem repeats frequently and can reuse historical solutions.
- Record deterministic commitments, frozen decisions, and online replanning restrictions.
- Identify available exact baselines, known feasible plans, or business rules.

### Exact-method checkpoint

Before building a metaheuristic:

1. formulate a compact exact model when practical;
2. solve a reduced or representative instance with PySCIPOpt;
3. determine whether the exact model already meets the time limit;
4. retain its relaxation or dual bound as a quality reference.

NP-hardness alone is not a reason to skip exact modeling.

## Algorithm families

### Constructive heuristics

Build a solution one decision at a time using regret, cheapest insertion, earliest deadline, best fit, savings, or priority scores.

Use them for:

- fast initial feasibility;
- restart diversity;
- repair after disruptive moves;
- online replanning with limited changes.

A constructive heuristic should expose tie-breaking and use a fixed seed when ties are randomized.

### Local search

Iteratively apply improving moves from a neighborhood.

Common neighborhoods:

- routing: relocate, swap, 2-opt, 2-opt-star, cross-exchange;
- scheduling: insertion, adjacent swap, critical-block move, resource reassignment;
- assignment: one-item reassignment, pair swap, ejection chain;
- location: open, close, swap, customer reassignment;
- packing: relocate item, swap items, merge or split bins.

Use best improvement when evaluations are cheap and first improvement when neighborhoods are large. Maintain an independent best-so-far solution.

### Simulated annealing

Use a trajectory search that may accept worsening moves:

```text
accept if delta <= 0
otherwise accept with probability exp(-delta / temperature)
```

Use SA when:

- local minima are common;
- a simple reversible move exists;
- tabu attributes are difficult to define;
- controlled diversification is useful.

Calibrate initial temperature from sampled positive move deltas. If the desired initial acceptance rate is `p0`, use approximately:

```text
T0 = -mean_positive_delta / log(p0)
```

Use geometric cooling, elapsed-time cooling, reheating after stagnation, or restart from an elite solution. Do not use arbitrary temperatures unrelated to objective scale.

### Tabu search

Use memory to prevent cycling while allowing non-improving moves.

Define:

- move attribute, such as `(customer, old_route, new_route)`;
- tabu tenure;
- aspiration rule, usually override tabu if a global best is improved;
- intensification trigger;
- diversification trigger.

Use dynamic tenure when search cycles or neighborhood density changes. Store attributes rather than full solutions unless the state space is tiny.

### Variable neighborhood search

Systematically change neighborhoods:

1. shake the incumbent with neighborhood `k`;
2. apply local improvement;
3. return to the first neighborhood after improvement;
4. otherwise advance to a larger or more disruptive neighborhood.

VNS is a strong default when several meaningful domain operators exist and no single neighborhood is consistently best.

### Genetic algorithms

Use a population only when the representation supports meaningful recombination.

Core cycle:

1. initialize a diverse feasible population;
2. evaluate and rank fitness;
3. select parents;
4. recombine with a representation-safe crossover;
5. mutate;
6. repair or decode;
7. optionally apply local search;
8. replace while preserving elites and diversity.

#### Representation choices

- Permutation: order crossover, partially mapped crossover, edge recombination.
- Binary: uniform, one-point, or problem-structured crossover.
- Assignment vector: uniform crossover plus capacity repair.
- Random keys: continuous keys decoded into an ordering.
- Route set: route-preserving crossover plus customer repair.

Do not use ordinary one-point crossover on a permutation without duplicate/missing-item repair.

#### Selection and replacement

- Tournament selection is robust and easy to control.
- Rank selection reduces sensitivity to extreme fitness values.
- Elitism should normally retain a small fraction, not the entire top half.
- Control duplicate chromosomes and monitor population diversity.
- Use steady-state replacement when expensive fitness evaluation favors incremental updates.

#### Memetic algorithms

Apply local search to selected offspring. This often improves routing, scheduling, and location performance more than increasing population size.

### Ant colony optimization

Use ACO primarily for constructive graph or sequence problems.

Transition desirability often combines:

```text
pheromone(i,j)^alpha * heuristic(i,j)^beta
```

Evaporate pheromone with rate `rho`, reinforce high-quality feasible solutions, and bound pheromone values to avoid stagnation. ACO is useful for TSP/VRP-like construction but is usually excessive for simple binary models.

### Particle swarm optimization

Use PSO for bounded continuous variables. Update velocity using inertia, personal best, and neighborhood/global best components.

For discrete supply-chain decisions, a direct PSO mapping often creates invalid states. Prefer a decoder, binary PSO with explicit repair, or a different algorithm.

### Differential evolution

Use SciPy differential evolution for bounded continuous black-box objectives:

```python
from scipy.optimize import differential_evolution

result = differential_evolution(
    objective,
    bounds,
    seed=seed,
    maxiter=max_iterations,
    popsize=population_multiplier,
    polish=True,
)
```

Encode hard constraints through a feasible parameterization or a robust repair. Penalty-only handling is acceptable only when violations are measured and penalties dominate possible objective gains.

### Large neighborhood search

Destroy part of a feasible solution and repair it:

- remove related customers, jobs, assignments, or periods;
- reinsert greedily, by regret, or with an exact subproblem;
- accept improvements or use SA-like acceptance.

LNS is especially effective for routing, assignment, and scheduling.

### Matheuristics

Combine heuristic exploration with PySCIPOpt:

- generate a feasible warm start for the full MIP;
- fix strategic variables and solve operational variables exactly;
- optimize a destroy/repair neighborhood as a restricted MIP;
- use LP values to guide construction;
- solve a reduced candidate set exactly;
- use exact subproblems to repair feasibility.

Keep the heuristic checker separate from the solver model so both can catch each other's errors.

## Representation and feasibility

### Prefer feasibility by construction

- Decode a customer permutation into capacity-feasible routes.
- Decode job priorities with a serial schedule-generation scheme.
- Use one-hot or assignment encodings that guarantee one choice per item.
- Keep frozen decisions outside mutable chromosomes.
- Represent each mandatory entity exactly once.

### Repair

Use deterministic repair when it is cheaper than rejecting candidates:

- remove duplicate entities and reinsert missing ones;
- move overloaded route customers using least-cost feasible insertion;
- shift jobs to satisfy precedence and calendars;
- reassign items from overloaded resources;
- close state-balance deficits in chronological order.

Record whether repair changes the candidate substantially. Excessive repair means the representation or operators are poorly aligned with constraints.

### Penalties

Use penalties for soft constraints or residual infeasibility:

```text
penalized = true_objective + sum_r penalty_r * violation_r
```

Calibrate each penalty against a defensible bound on objective improvement. Do not compare candidates solely by penalty if a feasible candidate exists; use feasibility-first ranking:

1. feasible dominates infeasible;
2. among feasible, compare true objective;
3. among infeasible, compare aggregate or lexicographic violation.

## Objective evaluation

- Implement one authoritative full evaluator first.
- Add incremental delta evaluation only after validating it against full recomputation.
- Recompute all affected route edges, setup transitions, inventory periods, or capacity rows.
- Cache immutable distances or costs, not mutable feasibility state.
- Periodically assert that incremental and full objective values agree.

## Initialization

Use a mixture of:

- deterministic greedy solution;
- randomized greedy construction;
- historical or incumbent plans;
- LP-guided rounding;
- diverse structured starts;
- repaired random solutions.

Do not fill a population with near-identical perturbations of one solution.

## Parameter calibration

### Population methods

Treat these as starting ranges, not guarantees:

- population size: scale with representation complexity and evaluation cost;
- crossover rate: commonly high when crossover is meaningful;
- mutation: low per gene, higher under stagnation;
- elite fraction: small enough to preserve turnover;
- local-search frequency: limited by evaluation budget.

### Trajectory methods

- SA initial temperature: calibrate from move deltas.
- Cooling: choose to fit the time budget, not a fixed generation count only.
- Tabu tenure: relate to problem size or neighborhood cycle length.
- Restart threshold: based on evaluations or elapsed time without improvement.
- VNS neighborhood order: least disruptive to most disruptive.

### Experimental tuning

1. choose representative training instances;
2. fix equal budgets;
3. use common random seeds across configurations;
4. compare median, best, variance, and feasibility rate;
5. reserve validation instances;
6. avoid tuning against the benchmark evaluator's hidden cases.

Use grid, random, or racing-style manual tuning with available libraries. Do not introduce unavailable tuning frameworks.

## Stopping conditions

Combine a hard limit with one or more:

- objective-evaluation limit;
- generation or iteration limit;
- no-improvement limit;
- target objective or valid gap;
- temperature floor;
- population convergence threshold.

Always return the best verified incumbent, not merely the current state at termination.

## Reproducibility and parallel runs

- Pass a local `random.Random(seed)` or NumPy generator through operators.
- Avoid hidden global random state.
- Record seed, parameters, environment, time limit, and instance digest.
- Run multiple seeds when randomness affects quality.
- Use standard-library multiprocessing only when evaluation is independent and process overhead is justified.
- Avoid nondeterministic shared mutation of global best state.

## Quality evaluation

Compare against:

- a trivial or business-rule baseline;
- a strong deterministic greedy heuristic;
- exact optimum on small instances;
- LP/MIP lower bound for minimization;
- best known feasible result;
- historical operational plan.

For minimization with valid bound `LB` and incumbent `UB`:

```text
relative_gap = (UB - LB) / max(1, abs(UB))
```

Across seeds report best, median, mean, standard deviation, feasibility rate, and runtime distribution. Do not use a convergence chart as a substitute for these values.

## Common failure modes

### Premature convergence

Symptoms:

- duplicate population;
- no new edges/assignments;
- low mutation effect;
- rapid early plateau.

Responses:

- increase mutation or shaking;
- restart part of the population;
- penalize duplicates;
- use niching or diversity measures;
- reduce selection pressure;
- add a different neighborhood.

### Slow convergence

Responses:

- improve initialization;
- use domain-specific moves;
- add local search;
- evaluate deltas incrementally;
- filter dominated or impossible moves;
- use a matheuristic neighborhood.

### Cycling

Responses:

- add tabu memory;
- randomize tie-breaking;
- increase tenure;
- detect repeated solution hashes;
- perturb before restarting local search.

### Attractive infeasibility

Responses:

- switch to feasibility-first ranking;
- strengthen decoder or repair;
- derive penalty bounds;
- reject unrepairable moves;
- independently validate every incumbent update.

### Parameter sensitivity

Responses:

- use adaptive mutation, tenure, or temperature;
- tune on multiple instances;
- report sensitivity;
- simplify the algorithm when gains are not robust.

### Incorrect delta evaluation

Responses:

- compare delta and full recomputation on randomized moves;
- periodically recompute from scratch;
- isolate state transitions;
- use immutable snapshots for best solutions.

## Deliverable format

Provide:

1. problem and representation;
2. hard-feasibility mechanism;
3. algorithm and operator definitions;
4. parameter values and stopping rule;
5. baseline and bound;
6. per-seed results;
7. best solution and independent validation;
8. limitations and optimality language.

Suggested result table:

| Seed | Feasible | Objective | Bound | Gap | Evaluations | Runtime |
|---|---:|---:|---:|---:|---:|---:|

## Final checklist

- The baseline is feasible.
- Every move preserves or repairs hard constraints.
- The best solution is deep-copied.
- Randomness is seeded.
- Incremental objective calculations are cross-checked.
- Equal budgets are used for comparisons.
- Exported output passes the evaluator.
- Optimality is not claimed without proof.

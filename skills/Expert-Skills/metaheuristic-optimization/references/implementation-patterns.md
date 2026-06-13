# Metaheuristic Implementation Patterns

Use these patterns as building blocks. Replace the objective, feasibility, and neighborhood callbacks with problem-specific logic.

## Contents

1. Simulated annealing
2. Order crossover and mutation
3. Tabu-search skeleton
4. Multi-seed evaluation
5. Incremental-evaluation checks

## Simulated annealing

```python
import copy
import math
import random
import time


def simulated_annealing(
    initial,
    neighbor,
    objective,
    feasible,
    seconds,
    seed=0,
    initial_temperature=None,
    cooling=0.9995,
    stagnation_reheat=5000,
):
    rng = random.Random(seed)
    current = copy.deepcopy(initial)
    if not feasible(current):
        raise ValueError("initial solution must be feasible")

    current_obj = objective(current)
    best = copy.deepcopy(current)
    best_obj = current_obj
    temperature = initial_temperature or max(1.0, 0.05 * abs(current_obj))
    initial_t = temperature
    deadline = time.monotonic() + seconds
    iterations = accepted = last_improvement = 0

    while time.monotonic() < deadline:
        candidate = neighbor(current, rng)
        iterations += 1
        if not feasible(candidate):
            continue

        candidate_obj = objective(candidate)
        delta = candidate_obj - current_obj
        if delta <= 0 or rng.random() < math.exp(-delta / max(temperature, 1e-12)):
            current = candidate
            current_obj = candidate_obj
            accepted += 1
            if candidate_obj < best_obj:
                best = copy.deepcopy(candidate)
                best_obj = candidate_obj
                last_improvement = iterations

        temperature *= cooling
        if iterations - last_improvement >= stagnation_reheat:
            temperature = max(temperature, 0.25 * initial_t)
            last_improvement = iterations

    return {
        "solution": best,
        "objective": best_obj,
        "iterations": iterations,
        "accepted": accepted,
        "seed": seed,
    }
```

## Permutation-safe genetic operators

Order crossover preserves a permutation without duplicate repair:

```python
def order_crossover(parent_a, parent_b, rng):
    n = len(parent_a)
    left, right = sorted(rng.sample(range(n), 2))
    child = [None] * n
    child[left:right] = parent_a[left:right]
    used = set(child[left:right])
    fill = [value for value in parent_b if value not in used]
    positions = list(range(right, n)) + list(range(0, left))
    for position, value in zip(positions, fill):
        child[position] = value
    return child


def swap_mutation(permutation, rng):
    child = list(permutation)
    i, j = rng.sample(range(len(child)), 2)
    child[i], child[j] = child[j], child[i]
    return child


def inversion_mutation(permutation, rng):
    child = list(permutation)
    left, right = sorted(rng.sample(range(len(child)), 2))
    child[left:right + 1] = reversed(child[left:right + 1])
    return child
```

For route problems, decode the permutation with capacity/time-window checks or use route-preserving crossover followed by missing-customer insertion.

## Tabu-search skeleton

```python
import copy
import time


def tabu_search(
    initial,
    enumerate_moves,
    apply_move,
    move_attribute,
    objective,
    feasible,
    seconds,
    tenure=10,
):
    current = copy.deepcopy(initial)
    current_obj = objective(current)
    best = copy.deepcopy(current)
    best_obj = current_obj
    tabu_until = {}
    iteration = 0
    deadline = time.monotonic() + seconds

    while time.monotonic() < deadline:
        iteration += 1
        selected = None
        selected_obj = float("inf")
        selected_attr = None

        for move in enumerate_moves(current):
            candidate = apply_move(current, move)
            if not feasible(candidate):
                continue
            candidate_obj = objective(candidate)
            attribute = move_attribute(current, move)
            is_tabu = tabu_until.get(attribute, -1) > iteration
            aspiration = candidate_obj < best_obj
            if (not is_tabu or aspiration) and candidate_obj < selected_obj:
                selected = candidate
                selected_obj = candidate_obj
                selected_attr = attribute

        if selected is None:
            break

        current = selected
        current_obj = selected_obj
        tabu_until[selected_attr] = iteration + tenure
        if current_obj < best_obj:
            best = copy.deepcopy(current)
            best_obj = current_obj

    return {"solution": best, "objective": best_obj, "iterations": iteration}
```

For a move with a natural reverse operation, mark the reverse attribute tabu rather than the forward attribute.

## Multi-seed evaluation

```python
import statistics


def run_seeds(solve_one, seeds):
    runs = [solve_one(seed) for seed in seeds]
    feasible = [run for run in runs if run.get("feasible", True)]
    if not feasible:
        return {"runs": runs, "feasibility_rate": 0.0}
    values = [run["objective"] for run in feasible]
    return {
        "runs": runs,
        "feasibility_rate": len(feasible) / len(runs),
        "best": min(values),
        "median": statistics.median(values),
        "mean": statistics.fmean(values),
        "stdev": statistics.stdev(values) if len(values) > 1 else 0.0,
    }
```

Use the same seed list and budget when comparing configurations.

## Incremental-evaluation checks

During development, verify delta calculations:

```python
def checked_delta(state, move, apply_move, full_objective, delta_objective, tol=1e-8):
    before = full_objective(state)
    candidate = apply_move(state, move)
    predicted = before + delta_objective(state, move)
    actual = full_objective(candidate)
    if abs(predicted - actual) > tol:
        raise AssertionError(
            f"delta mismatch: predicted={predicted}, actual={actual}, move={move}"
        )
    return candidate, actual
```

Run randomized operator tests before enabling fast deltas in the main search.

# PySCIPOpt Instrumentation

## Contents

1. Instrumentation objectives
2. Constraint and variable naming
3. Construction assertions
4. Embedding the evidence helper
5. Artifacts and their uses
6. IIS workflow
7. Search telemetry
8. Version and lifecycle boundaries

## 1. Instrumentation objectives

Prepare solver code to answer:

- What exact problem did SCIP receive?
- Which data keys created each major variable and constraint?
- How large was the original and transformed model?
- Was a solution found, and when?
- What were the incumbent, bound, gap, nodes, and LP iterations?
- Which rule families appear in an IIS?
- What parameters and solver version produced the run?
- Can the exported solution be independently reconstructed?

Instrumentation must observe the model without changing its semantics.

## 2. Constraint and variable naming

Use stable names that combine rule family and source keys:

```python
x[i, j, t] = model.addVar(name=f"ship[{i},{j},{t}]", lb=0.0)
model.addCons(
    quicksum(x[i, j, t] for j in destinations[i]) == demand[i, t],
    name=f"demand_balance[{i},{t}]",
)
```

Good families include:

- `demand_balance[item,period]`
- `capacity[resource,period]`
- `eligibility[item,resource]`
- `inventory_transition[item,period]`
- `activate_link[facility,period]`
- `time_propagation[vehicle,i,j]`

Names should be unique, stable across equivalent runs, and traceable to input.
Do not put large free-form text or floating-point values into names.

## 3. Construction assertions

Before `optimize()`:

```python
assert len(set(required_keys)) == len(required_keys)
assert all(key in capacity for key in required_capacity_keys)
assert all(math.isfinite(value) for value in cost.values())
assert created_capacity_rows == len(expected_capacity_keys)
```

For sparse variables, keep the feasible key set:

```python
arc_keys = {
    (vehicle, i, j)
    for vehicle in vehicles
    for i, j in feasible_arcs
}
x = {
    key: model.addVar(vtype="B", name=f"x[{','.join(map(str, key))}]")
    for key in sorted(arc_keys)
}
```

Do not silently use `dict.get(key, 0)` where a missing parameter should be an
error. Use defaults only when zero has an explicit domain meaning.

Track objective components separately:

```python
transport_cost = quicksum(cost[a] * x[a] for a in arc_keys)
shortage_cost = quicksum(penalty[k] * shortage[k] for k in shortage)
model.setObjective(transport_cost + shortage_cost, "minimize")
```

This allows independent component recomputation.

## 4. Embedding the evidence helper

Make the skill script importable:

```python
import sys
from pathlib import Path

skill_scripts = Path("/path/to/or-diagnosis-repair/scripts")
sys.path.insert(0, str(skill_scripts))

from scip_evidence import solve_with_evidence
```

Then solve:

```python
summary = solve_with_evidence(
    model,
    artifact_dir="diagnostics/baseline",
    context={
        "instance": str(instance_path),
        "seed": seed,
        "formulation": "time-indexed-v2",
    },
    time_limit=120,
    gap_limit=0.01,
    node_limit=None,
    generate_iis=True,
)
```

If the project should not depend on an external skill path, copy the helper
into the project and import the project-local copy.

The helper supports PySCIPOpt 6.2 interfaces available in this workspace. When
using another version, probe method availability before assuming identical
statistics or IIS behavior.

Use a dedicated artifact directory. On each call, the helper replaces only its
known generated filenames so that a prior `best.sol` or `iis.cip` cannot be
mistaken for evidence from the current run.

## 5. Artifacts and their uses

`scip_evidence.py` writes:

- `diagnostics.json`: compact summary for analysis;
- `model.cip`: exact original SCIP problem with names;
- `parameters.set`: changed SCIP parameters;
- `scip.log`: complete solver log;
- `scip_statistics.json`: native detailed statistics;
- `scip_statistics.txt`: human-readable statistics;
- `best.sol`: best solution only when the final status has a usable incumbent;
- `iis.cip`: IIS subproblem when infeasibility is proven and IIS succeeds.

Do not paste the full native statistics JSON into an agent context. Use the
compact summary first, then inspect targeted native sections.

## 6. IIS workflow

For proven infeasibility:

1. Generate IIS.
2. Count constraints by family.
3. Identify repeated entity, resource, and period keys.
4. Inspect source rows for those keys.
5. Compare the written equation and generated constraint.
6. Reproduce the contradiction in a coherent reduced case.
7. Repair only after classifying model, code, data, or requirement.

PySCIPOpt pattern:

```python
iis = model.generateIIS()
subproblem = iis.getSubscip()
constraint_names = [cons.name for cons in subproblem.getConss()]
subproblem.writeProblem("iis.cip")
```

IIS generation may be expensive. Use it after status confirmation, not on every
successful run.

## 7. Search telemetry

Capture at least:

```python
status = model.getStatus()
solutions = model.getNSols()
time = model.getSolvingTime()
nodes = model.getNNodes()
lp_iterations = model.getNLPIterations()
```

Only read a solution value after confirming both a stored solution and a status
that permits a usable incumbent. In particular, SCIP can store finite points
before proving the objective unbounded:

```python
status = str(model.getStatus()).lower().replace(" ", "")
has_incumbent = (
    model.getNSols() > 0
    and status
    not in {"infeasible", "inforunbd", "infeasibleorunbounded", "unbounded"}
)
if has_incumbent:
    objective = model.getObjVal()
    value = model.getVal(x[key])
```

For feasible runs also capture:

```python
primal = model.getPrimalbound()
dual = model.getDualbound()
gap = model.getGap()
```

Native statistics expose first-solution time, root iterations, heuristic
activity, presolve reductions, and tree details. Interpret them comparatively
under matched data and budgets.

## 8. Version and lifecycle boundaries

- Some methods are valid only after model transformation or solving.
- `getCondition()` may be unavailable when no current LP exists; treat failure
  to read it as missing evidence, not model failure.
- Objective, primal bound, and gap can be infinite or meaningless without an
  incumbent.
- Stored SCIP solutions are not automatically deliverable incumbents when the
  final problem status is unbounded.
- IIS is appropriate for infeasibility, not for timeout with no incumbent.
- Writing the original model before solve preserves a stable diagnostic
  artifact even when presolve deletes most rows.
- Solver logs and statistics do not validate exported business decisions.

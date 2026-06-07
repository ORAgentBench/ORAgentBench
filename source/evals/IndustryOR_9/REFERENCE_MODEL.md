# Reference Mathematical Model

This file is intended for benchmark designers. Hide it for blind agent runs.

The reference solver implements the public rules in `agent_envs/IndustryOR_9`
with `PySCIPOpt` and `SCIP relative gap = 0.0005`.

## Sets

- `T`: months.
- `P`: products.
- `F`: families.
- `K`: plants.
- `M`: materials.
- `S`: outsourcing suppliers.
- `C`: channels.
- `A_KP`: feasible plant-product capabilities.
- `A_SP`: feasible supplier-product terms.

## Variables

- `L[p] in {0,1}`: product launched.
- `A[f] in {0,1}`: family active.
- `Y[t,k,p] in {0,1}`: plant setup active.
- `U[t,s] in {0,1}`: supplier active.
- `Q[t,k,p] >= 0`: in-house production.
- `O[t,s,p] >= 0`: outsourced finished units.
- `X[t,c,p] >= 0`: sales fulfilled.
- `B[t,c,p] >= 0`: end-of-month backorders.
- `I[t,p] >= 0`: end-of-month inventory.

## Core Constraints

Launch and family links:

```text
L[p] <= A[family[p]]
A[f] <= sum_{p in family f} L[p]
sum_p L[p] >= min_launched_products
sum_f A[f] >= min_active_families
```

Family policies from `family_policy.csv`:

```text
A[TRUCK] + A[TRAIN] <= 1
A[BOAT] <= A[AIRPLANE]
sum_{t,p in BOAT}(production + outsourcing)
  <= sum_{t,p in TRAIN}(production + outsourcing)
```

Production setup and capacity:

```text
Q[t,k,p] <= max_units[k,p] * availability[t,k] * Y[t,k,p]
Q[t,k,p] >= min_batch[k,p] * Y[t,k,p]
Y[t,k,p] <= L[p]
sum_p Y[t,k,p] <= max_setup_campaigns[k]
sum_p labor[p] / productivity[k,p] * Q[t,k,p]
  <= monthly_labor_hours[k] * availability[t,k]
```

Material budgets:

```text
sum_{k,p} material_units[p,m] * Q[t,k,p] <= available_units[t,m]
```

Supplier rules:

```text
sum_p O[t,s,p] <= supplier_cap[t,s] * U[t,s]
sum_p O[t,s,p] >= supplier_min[t,s] * U[t,s]
O[t,s,p] <= supplier_product_cap[s,p] * U[t,s]
O[t,s,p] <= supplier_product_cap[s,p] * L[p]
```

Supplier-product pairs that are not allowed or not qualified are fixed to zero.
For each product:

```text
sum_{t,s} O[t,s,p] <= max_outsource_share[p] * sum_{t,c} X[t,c,p]
```

Demand and inventory:

```text
B[t,c,p] = B[t-1,c,p] + demand[t,c,p] * L[p] - X[t,c,p]
I[t,p] = I[t-1,p] + sum_k Q[t,k,p] + sum_s O[t,s,p] - sum_c X[t,c,p]
B[last,c,p] = 0
I[last,p] >= terminal_min_inventory[p] * L[p]
```

Monthly service caps, horizon fill rates, special fulfillment windows, and
warehouse capacity are enforced from the public tables.

## Objective

Maximize total net profit: revenue minus material, labor, plant overhead, setup,
launch, outsourcing, supplier fixed, holding, and backorder costs.

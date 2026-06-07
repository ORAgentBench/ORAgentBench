# Reference Model: IndustryOR_12

## Seed

The source row is `datasets/IndustryOR_fixedV2.jsonl`, id `12`, the fourth Hard
instance. The seed is Red Star Plastics Factory's fixed-charge production
problem for six container sizes. Each produced size activates dedicated
equipment with a fixed setup cost, and larger or equal-volume containers may
substitute for smaller demand.

## Expanded MILP

The reference model minimizes total cost over months `t`, plants `p`, products
`g`, channels `c`, and allowed substitution arcs `(d,s)` where demand product
`d` can be fulfilled by supplied product `s`.

Decision variables:

- `regular_production[t,p,g] >= 0`
- `overtime_production[t,p,g] >= 0`
- `setup[t,g] in {0,1}`
- `fulfillment[t,c,d,s] >= 0` for allowed substitution arcs
- `inventory[t,g] >= 0`

Objective:

```text
min production variable cost
  + overtime labor premium
  + product setup fixed activation cost
  + inventory holding cost
  + substitution oversizing cost
```

Key constraints:

- plant-product qualification by first allowed month,
- setup-linked plant-product campaign capacity,
- product-level minimum production if setup is active,
- plant-month regular and overtime labor capacity,
- plant-month resin-family capacity,
- exact monthly channel-product demand fulfillment,
- same-size direct-fill minimums and oversized substitution caps,
- product inventory balance,
- monthly warehouse capacity,
- terminal minimum inventory,
- contract exact-fulfillment commitments.

The implementation is in `scripts/solve_reference.py`; all business data are
loaded from `agent_envs/IndustryOR_12/data`.

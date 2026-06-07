# Reference Model

This hidden note documents the compact reference formulation used by
`scripts/solve_reference.py`. It is not part of the public task.

## Sets

- Vehicles `V`
- Stations `S`
- Bike types `K = {classic, ebike}`
- Depots `D`
- Directed route arcs for each vehicle from its home depot to stations, between
  stations, and back to the home depot
- Neighborhood groups `G`
- Curbside conflict groups `H`

## Decision Variables

- `x[v,i,j]` is 1 if vehicle `v` travels directly from node `i` to node `j`.
- `y[v,s]` is 1 if vehicle `v` visits station `s`.
- `classic_deliver[v,s]`, `classic_pickup[v,s]`,
  `ebike_deliver[v,s]`, and `ebike_pickup[v,s]` are transfer quantities.
- `t[v,s]` is the station arrival time.
- `load_classic[v,s]` and `load_ebike[v,s]` are truck loads after servicing
  station `s`.
- Final station inventory, target shortfall, and target surplus variables by
  bike type.
- Vehicle-use binaries and MTZ ordering variables.
- Pairwise precedence binaries for visits in the same curbside conflict group.

## Main Conditions

- Each vehicle route starts and ends at its listed home depot if it is used.
- Station flow balance links incoming and outgoing arcs to station visits.
- MTZ constraints remove subtours.
- Time constraints enforce travel, service time, shift limits, and curbside
  access windows.
- Truck classic/e-bike loads propagate along the selected route; total load and
  e-bike rack load remain within vehicle capacity.
- Station final classic/e-bike inventory respects nonnegativity and combined
  dock capacity.
- Direction, minimum-transfer, maximum-visit, first-wave inventory,
  depot-stock-by-type, neighborhood guardrail, and shared-curb rules are
  enforced.

## Objective

The reference minimizes evaluator-aligned cost:

- fixed vehicle dispatch cost,
- route travel cost,
- station handling cost,
- weighted final classic/e-bike target shortfall and surplus penalties.

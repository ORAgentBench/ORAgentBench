# Reference Model

This hidden note documents the compact reference formulation used by
`scripts/solve_reference.py`. It is not part of the public task.

## Sets

- Flights `F`
- Assignment options `O`, consisting of all contact gates plus the remote apron
- Gates `G`
- Facility-capacity rows `P`
- Connection flows `C`
- Same-aircraft rotation rows `R`
- MARS flexible gate-pair rows `M`
- Handler capacity rows `H`

## Decision Variables

- `x[f,o]` is 1 if flight `f` is assigned to option `o`.
- `z[c,o1,o2]` is 1 if a connection's inbound flight uses `o1` and outbound
  flight uses `o2`.

## Main Conditions

- Each flight selects exactly one option.
- Incompatible gate/flight and apron-forbidden options are removed.
- Flights with overlapping robust occupancy intervals cannot share a gate.
- Adjacent-gate safety conflicts are enforced for overlapping flights when at
  least one relevant aircraft meets the threshold.
- MARS pair conflicts are enforced for overlapping use of the two listed gates
  when either aircraft is a wide-body by the row threshold.
- Same-gate aircraft rotations force both flights to contact gates and use the
  same gate.
- Handler capacity rows limit total turnarounds and wide-body turnarounds by
  handler and departure bank.
- Remote apron simultaneous occupancy is capped.
- Security, immigration, and remote-bus passenger loads stay within declared
  terminal-bank capacities.
- Critical connection walking times are hard limits.

## Objective

The reference minimizes evaluator-aligned cost:

- gate walking cost for arriving/departing passengers,
- passenger-weighted connection walking cost,
- taxi-time cost,
- terminal mismatch penalties,
- remote apron penalties,
- noncritical connection excess penalties.

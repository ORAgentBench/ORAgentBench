# Reference Model

The reference model uses aggregate integer load variables by container and SKU,
binary container-use variables, and binary SKU-presence variables. It minimizes
fixed container costs plus SKU handling costs.

Main constraints:

- exact fulfillment of every SKU's required units,
- compatibility from container/SKU attributes plus explicit overrides,
- load-to-use linking,
- container maximum/minimum weight and pallet capacity,
- per-container dunnage minimum,
- A-to-C companion rule,
- pairwise co-loading conflicts,
- early wave and destination-lane commitments,
- family weight-share caps.

The model is intentionally a compact MIP rather than a carton-level assignment.

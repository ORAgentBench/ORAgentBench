# Reference Model

The reference model uses aggregate integer load variables by container and SKU,
binary container-use variables, binary SKU-presence variables, and binary
loading-slot assignment variables for used containers. It minimizes fixed
container costs plus SKU handling costs plus loading-slot handling charges.

Main constraints:

- exact fulfillment of every SKU's required units,
- compatibility from container/SKU attributes plus explicit overrides,
- load-to-use linking,
- container maximum/minimum weight and pallet capacity,
- per-container dunnage minimum,
- A-to-C companion rule,
- pairwise co-loading conflicts,
- early wave and destination-lane commitments,
- family weight-share caps,
- SKU split and per-container stack-height rules,
- customs-window throughput limits,
- lane-level documentation-sample ratios.
- one eligible loading-bay slot for each used container,
- bay-time slot capacity, wave loading deadlines, reefer plug eligibility,
  dangerous-goods escort eligibility, slot weight limits, and period-level
  forklift, inspection, reefer plug, DG escort, and loaded-weight capacities.

The model is intentionally a compact container/SKU MIP with a dock-scheduling
layer rather than a carton-level assignment.

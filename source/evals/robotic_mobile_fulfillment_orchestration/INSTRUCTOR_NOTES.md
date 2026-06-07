# Instructor Notes

This task is anchored to recent robotic mobile fulfillment system papers that
emphasize integrated order allocation, pod/rack selection, robot scheduling,
routing, and the need for decomposition or heuristic methods on realistic
instances.

The hidden evaluator intentionally checks several realistic rule layers:

- exact order-line fulfillment from shared pod inventory,
- station-level cold-chain and hazmat certification,
- fragile SKU restrictions for heavy pods,
- order station consistency and split limits,
- pod return buffers,
- robot non-overlap and battery reserve,
- robot maintenance windows that block both charging and pod carrying,
- charger capacity,
- aisle-group traffic limits,
- station active-order window limits,
- hazmat-to-food cleaning buffer.
- customer promise groups scored by excess completion spread.

The public docs disclose these rules in business language. The source-level
provenance file is retained only under `data/source` and must not be exported
to Harbor public files.

# Reference Model

The reference model is a stochastic robust maximum-covering mixed-integer program.

Binary variables choose at most one sampler method per candidate site. Integer variables set weekly sample counts. Scenario-tract binary variables indicate whether the accumulated detection signal reaches the published threshold. A continuous robust-floor variable is bounded by each scenario's covered risk value.

The objective maximizes expected covered risk value plus a weighted worst-scenario coverage floor, less deployment and weekly operating costs. Constraints enforce sampler eligibility, sample-count bounds, budget, lab hours, field hours, sample throughput, sampler-count limits, district caps, trunk group caps, adjacency conflicts, equity coverage in each scenario, and facility-alert composite reach.

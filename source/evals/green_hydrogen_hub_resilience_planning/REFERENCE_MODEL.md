# Reference Model

The reference solver builds a deterministic-equivalent mixed-integer model with
first-stage infrastructure decisions and scenario-adaptive hourly operating
decisions. It includes integer electrolyzer module states, startup limits,
storage recursions, tube-trailer trip counts, service floors, high-purity
polishing eligibility, water and emissions caps, and a linear CVaR tail-risk
term over scenario operating costs.

The bundled oracle reports the best incumbent found within the solve budget.
The hidden reward uses the feasible incumbent objective and falls back to the
MIP-gap quality formula when a valid bound is unavailable or coincides with the
incumbent.

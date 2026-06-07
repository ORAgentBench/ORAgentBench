# Reference Model

The reference oracle uses a relay-option mixed-integer model. For each relay,
the menu includes integer drop counts by response period, aircraft, and payload
type. Each relay-level option respects relay-payload eligibility,
aircraft-payload compatibility, aircraft-period availability, relay-period
accessibility, relay-period caps, and the relay safety cap. Candidate plans
are filtered by payload stock, total mission fuel, total crew preparation
hours, period trip/fuel/preparation capacities, aircraft-period capacities,
aircraft mission caps, final district coverage, and cumulative district targets
by period.

For each feasible plan, relay restoration probabilities are computed from the
public per-drop probabilities, period effectiveness multipliers, and weather
scenario multipliers. The evaluator computes the exact probability that at
least the required number of relays are restored in each scenario, enforces the
scenario floors, and scores the scenario-weighted probability.

The oracle uses only public data from `source/agent_envs/IndustryOR_17/data`.

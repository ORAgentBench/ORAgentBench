# Reference Model

The reference oracle uses exact enumeration over relay-level drop-count menus.
For each relay and payload type, the count is an integer and the relay-level
menu respects eligibility and the relay safety cap. Candidate plans are filtered
by payload stock, mission fuel, crew preparation hours, and district coverage.

For each feasible plan, relay restoration probabilities are computed from the
public per-drop probabilities. A dynamic program then computes the exact
probability that at least the required number of relays are restored. The plan
with the largest exact probability is written using the public CSV schema.

The oracle uses only public data from `source/agent_envs/IndustryOR_17_medium/data`.

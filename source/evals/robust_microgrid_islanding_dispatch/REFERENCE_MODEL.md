# Reference Model

The reference model is a two-stage robust/stochastic mixed-integer dispatch
model.

First-stage decisions choose hourly generator commitments, startups, and
shutdowns. Second-stage variables choose scenario-hour generator dispatch,
upward reserve, grid import, renewable use/curtailment, stationary battery
charging and discharging, EV charging and discharging, flexible-load
curtailment, and emergency critical-load shedding.

The objective minimizes expected operating cost plus a CVaR-style tail-risk
surcharge over scenario costs. Scenario costs include commitment, startup,
generation, grid imports, battery and EV cycling, renewable curtailment,
demand-response discomfort, and load-shedding penalties.

Hard constraints enforce cross-scenario commitment consistency, generator
minimum/maximum output, ramping, minimum up/down times, scenario power balance,
renewable availability, grid derates and islanding, storage and EV SOC
recursion, EV departure targets, reserve adequacy, islanding synchronous
reserve, grid-forming storage reserve, inertia support, demand-response rebound,
daily demand-response budget, critical load-shed caps, and emissions caps.

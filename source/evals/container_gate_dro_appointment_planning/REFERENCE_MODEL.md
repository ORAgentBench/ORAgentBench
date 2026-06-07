# Reference Model

The reference solver builds a time-indexed mixed-integer recourse model.

First-stage integer decisions are appointment quotas by slot and truck class
and extra yard teams by slot and yard block. Scenario integer recourse decisions
admit realized demand up to quotas and assign admitted trucks to eligible yard
blocks in service slots. Cumulative service cannot exceed cumulative
admissions, so queue is represented by prefix-flow balance instead of explicit
truck identities. End-of-day service equals admissions for every scenario and
class.

The objective minimizes fixed cost, expected scenario cost, and a linear CVaR
tail-risk term over the empirical scenarios. The model uses native PySCIPOpt
and public data only.

The strengthened version also reads the public inspection-lane mix limits,
shared swing-team pool limits, and scenario service commitments. These are hard
constraints in both the evaluator and reference model.

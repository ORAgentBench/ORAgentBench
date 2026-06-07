# Precision Agriculture Sprayer-Tanker Routing Eval

Hidden evaluation validates the public JSON route schema, all field coverage, sprayer tank and mix state, tender reload and onboard inventory state, synchronized sprayer-tender rendezvous events, route travel feasibility, field/weather time windows, pad blackouts and capacity, sensitive field spacing, cluster completion windows, and the reconstructed operating cost.

The reference oracle uses a deterministic synchronized construction with tender reload/refill timing. It reports a feasible incumbent and no dual bound, so Harbor quality scoring uses the benchmark fallback formula around the reference objective.

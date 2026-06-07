# Instructor Notes

This task is designed as an L5-style ORAgentBench item. The hard part is not the
CSV parsing; it is the interaction between first-stage observation choices and
scenario-dependent downlink recourse under memory, battery, antenna, deadline,
thermal, disaster-region ingest, cloud-usability, and tail-risk rules.

The public prompt explicitly warns agents that a monolithic exact model may be
tight under the five-minute solve budget and that a heuristic, decomposition,
warm start, restricted-window MIP, or repair method is acceptable if documented.

The hidden evaluator should remain the source of truth. Do not expose reference
objective values or the deterministic-equivalent model details in public files.

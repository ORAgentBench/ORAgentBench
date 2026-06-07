Read 107 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-dpsk-claude-code
Grouped them into 107 agent/task score(s) across 1 agent(s).
Recomputed 8 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 13 missing multi-step reward(s) as infeasible with zero quality.

Agent: claude-code / deepseek-v4-pro[1m]
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.5000 | 0.5080 | 0.3125 | 0.4709 | 0.3750 | 0.4460 |
| medium | 41 | 41 | 1 | 0.5610 | 0.5024 | 0.3594 | 0.4627 | 0.4266 | 0.4417 |
| hard | 34 | 34 | 1 | 0.1765 | 0.3870 | 0.0594 | 0.1928 | 0.0853 | 0.2146 |
| all | 107 | 107 | 1 | 0.4206 | 0.4960 | 0.2500 | 0.4179 | 0.3027 | 0.4108 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 10 | 0.3125 | 10 | 0.3125 |
| medium | 41 | 41 | 16 | 0.3902 | 16 | 0.3902 |
| hard | 34 | 34 | 1 | 0.0294 | 1 | 0.0294 |
| all | 107 | 107 | 27 | 0.2523 | 27 | 0.2523 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 6 | 0 | 10 | 16 |
| medium | 41 | 3 | 7 | 1 | 15 | 15 |
| hard | 34 | 5 | 4 | 1 | 1 | 23 |
| all | 107 | 8 | 17 | 2 | 26 | 54 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 25268865 | 23923200 | 502268 | 31.246625 | 5.1706 | 5.1706 |
| medium | 45 | 45 | 98918999 | 96351104 | 2151947 | 93.638898 | 18.9956 | 18.9956 |
| hard | 35 | 34 | 164366887 | 161243520 | 2850779 | 129.335884 | 33.1912 | 33.1912 |
| all | 112 | 111 | 288554751 | 281517824 | 5504994 | 254.221407 | 19.3582 | 19.3582 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-dpsk-claude-code/oragentbench-run-dpsk-claude-code.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-dpsk-claude-code/oragentbench-run-dpsk-claude-code.md

Read 107 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-all-codex
Grouped them into 107 agent/task score(s) across 1 agent(s).
Recomputed 8 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 11 missing multi-step reward(s) as infeasible with zero quality.

Agent: codex / gpt-5.3-codex
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.8750 | 0.3360 | 0.5850 | 0.4868 | 0.6817 | 0.3891 |
| medium | 41 | 41 | 1 | 0.6585 | 0.4801 | 0.3506 | 0.4214 | 0.4532 | 0.3988 |
| hard | 34 | 34 | 1 | 0.2941 | 0.4625 | 0.1953 | 0.3919 | 0.2283 | 0.3939 |
| all | 107 | 107 | 1 | 0.6075 | 0.4906 | 0.3713 | 0.4561 | 0.4501 | 0.4296 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 19 | 0.5938 | 19 | 0.5938 |
| medium | 41 | 41 | 17 | 0.4146 | 17 | 0.4146 |
| hard | 34 | 34 | 7 | 0.2059 | 7 | 0.2059 |
| all | 107 | 107 | 43 | 0.4019 | 43 | 0.4019 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 9 | 1 | 18 | 4 |
| medium | 41 | 1 | 9 | 7 | 11 | 13 |
| hard | 34 | 7 | 3 | 0 | 7 | 17 |
| all | 107 | 8 | 21 | 8 | 36 | 34 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 10381971 | 9066112 | 397337 | 9.452041 | 8.8963 | 8.8963 |
| medium | 45 | 45 | 34018194 | 31006720 | 1161616 | 26.958879 | 15.8718 | 15.8718 |
| hard | 36 | 36 | 43114760 | 39888512 | 1277457 | 30.510822 | 23.6079 | 23.6079 |
| all | 113 | 113 | 87514925 | 79961344 | 2836410 | 66.921742 | 16.3610 | 16.3610 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-all-codex/oragentbench-run-all-codex.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-all-codex/oragentbench-run-all-codex.md

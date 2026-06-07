Read 107 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-opus-4-6
Grouped them into 107 agent/task score(s) across 1 agent(s).
Recomputed 8 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 15 missing multi-step reward(s) as infeasible with zero quality.

Agent: claude-code / claude-opus-4-6-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.8125 | 0.3966 | 0.5574 | 0.4820 | 0.6424 | 0.4107 |
| medium | 41 | 41 | 1 | 0.5610 | 0.5024 | 0.3178 | 0.4301 | 0.3989 | 0.4169 |
| hard | 34 | 34 | 1 | 0.1765 | 0.3870 | 0.1425 | 0.3341 | 0.1473 | 0.3406 |
| all | 107 | 107 | 1 | 0.5140 | 0.5022 | 0.3338 | 0.4466 | 0.3918 | 0.4350 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 18 | 0.5625 | 18 | 0.5625 |
| medium | 41 | 41 | 16 | 0.3902 | 16 | 0.3902 |
| hard | 34 | 34 | 5 | 0.1471 | 5 | 0.1471 |
| all | 107 | 107 | 39 | 0.3645 | 39 | 0.3645 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 1 | 8 | 1 | 17 | 5 |
| medium | 41 | 10 | 7 | 5 | 11 | 8 |
| hard | 34 | 14 | 1 | 0 | 5 | 14 |
| all | 107 | 25 | 16 | 6 | 33 | 27 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 19514456 | 18208509 | 300626 | 26.318959 | 8.2020 | 8.2020 |
| medium | 42 | 41 | 40274706 | 36325387 | 1464875 | 57.183617 | 22.6793 | 23.2322 |
| hard | 35 | 34 | 68473615 | 62462601 | 1791172 | 68.903368 | 30.8978 | 31.8063 |
| all | 109 | 107 | 128262777 | 116996497 | 3556673 | 152.405945 | 21.0680 | 21.4617 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-opus-4-6/oragentbench-run-opus-4-6.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-opus-4-6/oragentbench-run-opus-4-6.md

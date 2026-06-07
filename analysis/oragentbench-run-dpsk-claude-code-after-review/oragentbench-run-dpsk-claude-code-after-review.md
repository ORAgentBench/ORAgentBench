Read 107 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-dpsk-claude-code-after-review
Grouped them into 107 agent/task score(s) across 1 agent(s).
Recomputed 8 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 9 missing multi-step reward(s) as infeasible with zero quality.

Agent: claude-code / deepseek-v4-pro-guan-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.4375 | 0.5040 | 0.2514 | 0.4185 | 0.3135 | 0.4134 |
| medium | 41 | 41 | 1 | 0.4878 | 0.5061 | 0.2846 | 0.4192 | 0.3313 | 0.4050 |
| hard | 34 | 34 | 1 | 0.2353 | 0.4306 | 0.0785 | 0.2471 | 0.1242 | 0.2664 |
| all | 107 | 107 | 1 | 0.3925 | 0.4906 | 0.2092 | 0.3805 | 0.2602 | 0.3778 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 9 | 0.2812 | 9 | 0.2812 |
| medium | 41 | 41 | 12 | 0.2927 | 12 | 0.2927 |
| hard | 34 | 34 | 2 | 0.0588 | 2 | 0.0588 |
| all | 107 | 107 | 23 | 0.2150 | 23 | 0.2150 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 5 | 1 | 8 | 18 |
| medium | 41 | 6 | 8 | 3 | 9 | 15 |
| hard | 34 | 8 | 6 | 0 | 2 | 18 |
| all | 107 | 14 | 19 | 4 | 19 | 51 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 29922596 | 28474752 | 619616 | 36.966996 | 6.9699 | 6.9699 |
| medium | 46 | 46 | 107513198 | 104704000 | 2161775 | 88.714563 | 22.1976 | 22.1976 |
| hard | 37 | 37 | 181858392 | 178244992 | 2903200 | 135.095013 | 31.5367 | 31.5367 |
| all | 115 | 115 | 319294186 | 311423744 | 5684591 | 260.776572 | 20.9651 | 20.9651 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-dpsk-claude-code-after-review/oragentbench-run-dpsk-claude-code-after-review.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-dpsk-claude-code-after-review/oragentbench-run-dpsk-claude-code-after-review.md

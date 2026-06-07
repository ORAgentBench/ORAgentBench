Read 107 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-deepseek
Grouped them into 107 agent/task score(s) across 1 agent(s).
Recomputed 8 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 13 missing multi-step reward(s) as infeasible with zero quality.

Agent: claude-code / deepseek-v4-flash
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.7188 | 0.4568 | 0.4889 | 0.4918 | 0.5655 | 0.4402 |
| medium | 41 | 41 | 1 | 0.3659 | 0.4877 | 0.2152 | 0.3798 | 0.2600 | 0.3882 |
| hard | 34 | 34 | 1 | 0.2941 | 0.4625 | 0.0898 | 0.2540 | 0.1579 | 0.2855 |
| all | 107 | 107 | 1 | 0.4486 | 0.4997 | 0.2572 | 0.4137 | 0.3189 | 0.4085 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 16 | 0.5000 | 16 | 0.5000 |
| medium | 41 | 41 | 10 | 0.2439 | 10 | 0.2439 |
| hard | 34 | 34 | 3 | 0.0882 | 3 | 0.0882 |
| all | 107 | 107 | 29 | 0.2710 | 29 | 0.2710 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 7 | 1 | 15 | 9 |
| medium | 41 | 4 | 5 | 2 | 8 | 22 |
| hard | 34 | 3 | 7 | 1 | 2 | 21 |
| all | 107 | 7 | 19 | 4 | 25 | 52 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 38188306 | 14692352 | 679648 | 142.082466 | 9.3226 | 9.3226 |
| medium | 43 | 43 | 143630016 | 105814144 | 2939999 | 268.336566 | 21.8205 | 21.8205 |
| hard | 36 | 36 | 205882039 | 189103872 | 3833562 | 236.504829 | 25.0727 | 25.0727 |
| all | 111 | 111 | 387700361 | 309610368 | 7453209 | 646.923861 | 19.2723 | 19.2723 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-deepseek/oragentbench-run-deepseek.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-deepseek/oragentbench-run-deepseek.md

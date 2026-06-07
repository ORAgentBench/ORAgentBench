Read 535 raw trial result(s) from /home/ljj/code/ORClaw/ORAgentBench/ORAgentBench-trajectories/jobs/oragentbench-run-all-claude-code
Grouped them into 535 agent/task score(s) across 5 agent(s).
Recomputed 40 multi-step raw trial(s) with all-step feasibility and mean step quality.
Counted 59 missing multi-step reward(s) as infeasible with zero quality.

Agent: claude-code / MiniMax-M2.7-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.4062 | 0.4990 | 0.2344 | 0.4209 | 0.2917 | 0.4126 |
| medium | 41 | 41 | 1 | 0.1707 | 0.3809 | 0.0597 | 0.1971 | 0.0967 | 0.2365 |
| hard | 34 | 34 | 1 | 0.1176 | 0.3270 | 0.0634 | 0.2391 | 0.0815 | 0.2508 |
| all | 107 | 107 | 1 | 0.2243 | 0.4191 | 0.1131 | 0.3010 | 0.1502 | 0.3149 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 8 | 0.2500 | 8 | 0.2500 |
| medium | 41 | 41 | 4 | 0.0976 | 4 | 0.0976 |
| hard | 34 | 34 | 2 | 0.0588 | 2 | 0.0588 |
| all | 107 | 107 | 14 | 0.1308 | 14 | 0.1308 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 5 | 1 | 7 | 19 |
| medium | 41 | 2 | 3 | 3 | 1 | 32 |
| hard | 34 | 2 | 2 | 0 | 2 | 28 |
| all | 107 | 4 | 10 | 4 | 10 | 79 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 62647408 | 48638915 | 1016335 | 120.104209 | 9.6790 | 9.6790 |
| medium | 42 | 42 | 142905575 | 113829939 | 2353500 | 247.082316 | 16.0975 | 16.0975 |
| hard | 34 | 34 | 135768537 | 123201450 | 1750736 | 160.328338 | 13.0442 | 13.0442 |
| all | 108 | 108 | 341321520 | 285670304 | 5120571 | 527.514863 | 13.2345 | 13.2345 |

Agent: claude-code / claude-sonnet-4-6-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.6250 | 0.4919 | 0.4387 | 0.4936 | 0.5008 | 0.4590 |
| medium | 41 | 41 | 1 | 0.5366 | 0.5049 | 0.2140 | 0.3770 | 0.3107 | 0.3624 |
| hard | 34 | 34 | 1 | 0.2647 | 0.4478 | 0.1571 | 0.3376 | 0.1843 | 0.3473 |
| all | 107 | 107 | 1 | 0.4766 | 0.5018 | 0.2631 | 0.4174 | 0.3274 | 0.4056 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 14 | 0.4375 | 14 | 0.4375 |
| medium | 41 | 41 | 10 | 0.2439 | 10 | 0.2439 |
| hard | 34 | 34 | 6 | 0.1765 | 6 | 0.1765 |
| all | 107 | 107 | 30 | 0.2804 | 30 | 0.2804 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 1 | 6 | 0 | 14 | 11 |
| medium | 41 | 5 | 12 | 3 | 7 | 14 |
| hard | 34 | 11 | 3 | 2 | 4 | 14 |
| all | 107 | 17 | 21 | 5 | 25 | 39 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 21141864 | 19271835 | 553803 | 20.631219 | 7.6740 | 7.6740 |
| medium | 45 | 45 | 71441689 | 61670076 | 2430541 | 86.170877 | 19.9102 | 19.9102 |
| hard | 37 | 37 | 120240611 | 106213975 | 2416154 | 85.151586 | 28.7180 | 28.7180 |
| all | 114 | 114 | 212824164 | 187155886 | 5400498 | 191.953682 | 19.3342 | 19.3342 |

Agent: claude-code / deepseek-v4-pro-guan-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.7500 | 0.4399 | 0.4521 | 0.4858 | 0.5514 | 0.4222 |
| medium | 41 | 41 | 1 | 0.6098 | 0.4939 | 0.3414 | 0.4277 | 0.4309 | 0.4112 |
| hard | 34 | 34 | 1 | 0.2059 | 0.4104 | 0.1356 | 0.3054 | 0.1525 | 0.3249 |
| all | 107 | 107 | 1 | 0.5234 | 0.5018 | 0.3091 | 0.4282 | 0.3785 | 0.4187 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 15 | 0.4688 | 15 | 0.4688 |
| medium | 41 | 41 | 17 | 0.4146 | 17 | 0.4146 |
| hard | 34 | 34 | 4 | 0.1176 | 4 | 0.1176 |
| all | 107 | 107 | 36 | 0.3364 | 36 | 0.3364 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 9 | 1 | 14 | 8 |
| medium | 41 | 1 | 8 | 5 | 12 | 15 |
| hard | 34 | 8 | 2 | 1 | 4 | 19 |
| all | 107 | 9 | 19 | 7 | 30 | 42 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 29783657 | 28315136 | 575074 | 35.877023 | 5.9749 | 5.9749 |
| medium | 44 | 44 | 92819314 | 90111360 | 1980511 | 101.417351 | 17.3387 | 17.3387 |
| hard | 38 | 38 | 147471814 | 144288128 | 2631036 | 110.883351 | 25.0801 | 25.0801 |
| all | 114 | 114 | 270074785 | 262714624 | 5186621 | 248.177725 | 16.7294 | 16.7294 |

Agent: claude-code / kimi-k2.6-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.6250 | 0.4919 | 0.3639 | 0.4724 | 0.4510 | 0.4344 |
| medium | 41 | 41 | 1 | 0.5122 | 0.5061 | 0.2400 | 0.3642 | 0.3308 | 0.3752 |
| hard | 34 | 34 | 1 | 0.2353 | 0.4306 | 0.1373 | 0.3395 | 0.1569 | 0.3306 |
| all | 107 | 107 | 1 | 0.4579 | 0.5006 | 0.2444 | 0.3990 | 0.3115 | 0.3950 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 12 | 0.3750 | 12 | 0.3750 |
| medium | 41 | 41 | 14 | 0.3415 | 14 | 0.3415 |
| hard | 34 | 34 | 4 | 0.1176 | 4 | 0.1176 |
| all | 107 | 107 | 30 | 0.2804 | 30 | 0.2804 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 1 | 8 | 1 | 11 | 11 |
| medium | 41 | 10 | 7 | 6 | 8 | 10 |
| hard | 34 | 20 | 4 | 0 | 4 | 6 |
| all | 107 | 31 | 19 | 7 | 23 | 27 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 35902838 | 33624064 | 878707 | 46.240146 | 14.5602 | 14.5602 |
| medium | 45 | 45 | 92036349 | 87756800 | 2215140 | 82.217621 | 28.7630 | 28.7630 |
| hard | 38 | 38 | 114782066 | 109117440 | 2557120 | 43.121211 | 34.7034 | 34.7034 |
| all | 115 | 115 | 242721253 | 230498304 | 5650967 | 171.578978 | 26.7738 | 26.7738 |

Agent: claude-code / qwen3.6-plus-cc
Retained 107 raw attempt(s) across 107 task(s); attempts/task: 1.
Attempt-level score mean/std by difficulty
| difficulty | tasks | attempts | attempts/task | avg feasible | feasible std | avg quality / 2 | quality / 2 std | avg scalar reward (legacy) | reward std |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 1 | 0.6250 | 0.4919 | 0.4319 | 0.4879 | 0.4963 | 0.4549 |
| medium | 41 | 41 | 1 | 0.3902 | 0.4939 | 0.1454 | 0.3021 | 0.2270 | 0.3287 |
| hard | 34 | 34 | 1 | 0.1176 | 0.3270 | 0.0294 | 0.1715 | 0.0588 | 0.1919 |
| all | 107 | 107 | 1 | 0.3738 | 0.4861 | 0.1942 | 0.3740 | 0.2541 | 0.3781 |

Pass rates by difficulty (success: feasible and quality / 2 > 0.4; multi-step uses all-step feasibility and mean step quality)
| difficulty | tasks | attempts | pass@n_attempts | pass@n rate | pass^n_attempts | pass^n rate |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 14 | 0.4375 | 14 | 0.4375 |
| medium | 41 | 41 | 8 | 0.1951 | 8 | 0.1951 |
| hard | 34 | 34 | 1 | 0.0294 | 1 | 0.0294 |
| all | 107 | 107 | 23 | 0.2150 | 23 | 0.2150 |

Attempt-level outcome counts by difficulty
| difficulty | attempts | timeout no feasible | feasible q<0.7 | feasible 0.7<=q<=1 | feasible q>1 | other no feasible |
|---|---:|---:|---:|---:|---:|---:|
| easy | 32 | 0 | 6 | 1 | 13 | 12 |
| medium | 41 | 6 | 8 | 4 | 4 | 19 |
| hard | 34 | 8 | 3 | 0 | 1 | 22 |
| all | 107 | 14 | 17 | 5 | 18 | 53 |

Agent usage by difficulty
| difficulty | calls | nonzero calls | input | cache | output | cost usd | avg exec min | avg exec nonzero min |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| easy | 32 | 32 | 42270046 | 40827128 | 589209 | 44.117580 | 7.3549 | 7.3549 |
| medium | 43 | 43 | 119015269 | 114216646 | 2016567 | 105.711794 | 20.8253 | 20.8253 |
| hard | 35 | 35 | 178586053 | 172907762 | 2251684 | 125.655451 | 28.0122 | 28.0122 |
| all | 110 | 110 | 339871368 | 327951536 | 4857460 | 275.484825 | 19.1934 | 19.1934 |
Wrote aggregate JSON: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-all-claude-code/oragentbench-run-all-claude-code.json
Wrote markdown summary: /home/ljj/code/ORClaw/ORAgentBench/analysis/oragentbench-run-all-claude-code/oragentbench-run-all-claude-code.md

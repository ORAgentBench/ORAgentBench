# Instructor Notes

The task is adapted from wastewater surveillance site-selection papers but is not a direct reproduction. The final benchmark transforms COVID-focused sewer graph and SWMM-based point-selection ideas into a multi-pathogen public-health selection/covering problem with laboratory and field logistics.

The main modeling pitfalls are treating all site coverage as deterministic without scenario thresholds, ignoring method-specific detection and resource use, missing equity coverage constraints, and double-selecting adjacent sewer sites. Greedy coverage can find useful incumbents, but the final score depends on interacting knapsack and robust covering constraints.

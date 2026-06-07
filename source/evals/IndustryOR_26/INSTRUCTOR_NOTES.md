# Instructor Notes

Seed id `26` is the classic 24-hour convenience-store shift covering problem:
choose fixed-start continuous eight-hour shifts to cover period staffing
requirements with the minimum number of salespeople.

The original expansion has been preserved separately as `IndustryOR_26_medium`.
This harder version keeps the same shift-covering core but adds semantically
thicker staffing policies: special cold-chain receiving skills, lead continuity
across transition windows, cross-day night-recovery coupling, and weekly
contract bands by role/contract type. The task should be L4 because a correct
agent must combine period coverage, skill matrices, day-flag activation,
cross-period absolute-difference rules, and cross-day aggregate limits while
still using a compact template-count model.

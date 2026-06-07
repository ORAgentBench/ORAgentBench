# Instructor Notes

Seed id `26` is the classic 24-hour convenience-store shift covering problem:
choose fixed-start continuous eight-hour shifts to cover period staffing
requirements with the minimum number of salespeople.

The expansion preserves the shift-covering core while adding realistic but
contained constraints: role-skill coverage, delivery and promo demand
adjustments, handoff windows, template availability caps, labor budget, and
relief-share controls. The task is meant to test whether an agent can build a
compact set-covering style model from moderately messy tables. It should remain
medium L3, not hard L4, because the variable set is modest and a direct integer
model solves comfortably.

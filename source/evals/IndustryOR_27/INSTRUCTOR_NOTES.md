# Instructor Notes

Seed id `27` is a two-process factory product-mix problem with sparse machine
eligibility, processing times, machine-hour limits, material costs, prices, and
profit maximization.

The original top-end medium expansion has been preserved as
`IndustryOR_27_medium`. This L5 version should reward agents that keep the
natural aggregate route-allocation model but add stateful released-inventory
recursion, route-level yields, quality-release lag, unreleased pipeline caps,
setup-hour loads inside machine capacity, material reserves, cumulative
channel-mix share rules, campaign start/continuation binaries, restart
penalties, minimum run windows, and shared setup-crew capacity. The model is
still recognizable as the seed two-stage factory product-mix problem, but a
correct solution now needs a release pipeline and a campaign-transition policy,
not just monthwise capacity accounting.

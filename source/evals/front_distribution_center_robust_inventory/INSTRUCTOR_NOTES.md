# Instructor Notes

This L2 task is designed to test whether an agent recognizes a small stochastic inventory MIP rather than treating each basket independently. The main modeling hooks are case-pack inventory, multi-item basket consumption, storage-class capacity, and a tail-risk term for priority baskets.

The task is intentionally not a full Wasserstein DRO implementation. It is a benchmark-scale scenario approximation inspired by the paper's FDC setting and risk-aware distributional robustness, with enough structure to be realistic but still suitable for an Easy/L2 solve.

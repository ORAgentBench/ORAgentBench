# Instructor Notes

Environment: `IndustryOR_3_easy`

This variant still removes the hard task's multi-period workforce, setup,
backorder, and service-window layers. The hardening adds a small amount of
realistic mixed-integer structure: supplier batch terms, a shared outsourcing
ceiling, material pools, and channel commitments. It should remain fast for a
direct MIP while no longer being solvable as a plain continuous LP.

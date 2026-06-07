# Instructor Notes

This task is based on a 2024 Computers & Operations Research paper on
distributionally robust inventory-transportation optimization for petroleum
products. The benchmark keeps the petroleum replenishment, inventory, demand
ambiguity, and integrated transportation structure, but uses synthetic
medium-scale regional data. The hardened version adds two realistic fueling
points, two extra stress scenarios, depot/product loading-shift caps, and
take-or-pay terminal-depot commitments.

The intended modeling burden is not a standard deterministic network flow:
agents must connect a scenario-neutral inbound plan with scenario-specific
inventory and delivery recourse, preserve depot reserves, satisfy station
service floors, manage product-specific loading shifts, satisfy contractual
minimum lifts, and optimize against a worst-scenario distributional stress term.
Strong solutions should either use a tight MIP or combine first-stage buffer
heuristics with scenario repair/refinement.

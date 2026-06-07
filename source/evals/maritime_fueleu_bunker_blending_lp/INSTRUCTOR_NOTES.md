# Instructor Notes

This task is adapted from recent bunker procurement and marine-fuel uncertainty work, then transformed into a continuous LP for FuelEU-style planning. It intentionally avoids integer selection decisions. The modeling burden comes from scenario expansion, compatibility joins, and linear carbon/risk accounting.

The instance should be large enough that an inefficient dense formulation is painful, while a sparse LP with eligible fuel arcs solves comfortably under the 5-minute oracle budget.

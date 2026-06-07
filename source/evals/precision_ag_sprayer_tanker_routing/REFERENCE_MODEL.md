# Reference Model

The benchmark is a rich synchronized CVRP/TSP variant inspired by sprayer and tender-tanker routing. A full exact formulation would combine route ordering, field assignment, continuous event times, sprayer tank inventory, tender onboard inventory, product mix state, pad congestion, weather-window feasibility, and synchronization constraints.

The reference implementation uses an engineered constructive heuristic:

1. Partition fields into geographically and chemically coherent sprayer tours.
2. Insert refill pads before tank inventory becomes infeasible.
3. Insert rinse events at water-capable pads before residue-family changes.
4. Run the sprayer plans as an event-driven simulation so refill requests from different sprayers are interleaved by actual arrival time instead of by whole-route order.
5. Schedule tender reloads and synchronized refills, repairing pad blackout and turnover conflicts by delaying the affected service interval.
6. Score multiple route constructions through the same evaluator used by Harbor tests and keep the best feasible incumbent.

No hidden solved solution is copied by the Harbor oracle; `solve_reference.py` reconstructs the incumbent from the public data and its route-building logic.

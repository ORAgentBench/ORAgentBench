# Reference Mathematical Model

This file is intended for benchmark designers or instructors. If the
environment is used as a blind agent benchmark, do not include this file in the
agent-visible context.

## Exact Conceptual Model

### Sets

- \(N\): nodes.
- \(E\): directed edges.
- \(P\): candidate projects.
- \(K\): OD pairs.
- \(E^H \subseteq E\): high-stress edges.
- \(N^H \subseteq N\): high-stress nodes.
- \(P^E\): edge-upgrade projects.
- \(P^N\): node-treatment projects.
- \(D\): dependency pairs \((p,q)\), meaning project \(p\) requires project \(q\).

### Parameters

- \(c_p\): lane-km-equivalent cost.
- \(g_p\): capital cost in millions of CAD.
- \(b_p\): 1 if project \(p\) is equity-priority.
- \(d_p\): 1 if project \(p\) is in the downtown disruption zone.
- \(B^E, B^N, B^G\): edge, node, and capital budgets.
- \(M\): maximum selected project count.
- \(D^{max}\): maximum downtown-disruption project count.
- \(\alpha\): minimum equity-priority capital fraction.
- \(\tau_e\): travel time on edge \(e\).
- \(r_k\): resident weight for OD pair \(k\).
- \(j_k\): job or service opportunities for OD pair \(k\).
- \(p(e)\): edge-upgrade project required by high-stress edge \(e\).
- \(q(n)\): node-treatment project for high-stress node \(n\).
- \(H(n)\): high-stress edge-upgrade projects incident to high-stress node \(n\).
- \(T_1,T_2,s_1,s_2\): piecewise impedance parameters.

### Variables

- \(x_p \in \{0,1\}\): project \(p\) is selected.
- \(y^k_e \in \{0,1\}\): OD \(k\)'s selected route uses edge \(e\).
- \(u_k \in \{0,1\}\): OD \(k\) takes a virtual unserved edge with time \(T_2\).
- \(t_k \ge 0\): selected route travel time.
- \(z_k \in [0,1]\): impedance value for OD \(k\).

### Portfolio Constraints

\[
\sum_{p\in P^E} c_p x_p \le B^E
\]

\[
\sum_{p\in P^N} c_p x_p \le B^N
\]

\[
\sum_{p\in P} g_p x_p \le B^G
\]

\[
\sum_{p\in P} x_p \le M
\]

\[
\sum_{p\in P} d_p x_p \le D^{max}
\]

\[
\sum_{p\in P} b_p g_p x_p \ge \alpha \sum_{p\in P} g_p x_p
\]

\[
x_p \le x_q \qquad (p,q)\in D
\]

### Routing Constraints

For each OD pair \(k=(o_k,d_k)\), use one unit of flow either through real
edges or through the virtual unserved edge:

\[
\sum_{e\in\delta^+(i)} y^k_e - \sum_{e\in\delta^-(i)} y^k_e
+ \mathbf{1}_{i=o_k}u_k - \mathbf{1}_{i=d_k}u_k =
\begin{cases}
1, & i=o_k,\\
-1, & i=d_k,\\
0, & \text{otherwise.}
\end{cases}
\]

\[
t_k = \sum_{e\in E}\tau_e y^k_e + T_2 u_k
\]

High-stress edge availability:

\[
y^k_e \le x_{p(e)} \qquad e\in E^H,\ k\in K
\]

High-stress node passability for upgraded high-stress edges:

\[
y^k_e \le x_{q(n)} + x_h
\qquad e\in E^H,\ n\in e\cap N^H,\ h\in H(n),\ k\in K
\]

This compactly encodes the business rule "node treatment selected OR all
incident high-stress edge projects selected." If \(x_{q(n)}=0\), then every
\(x_h\) for \(h\in H(n)\) must be 1 before \(y^k_e\) can be 1.

### Piecewise Impedance Objective

\[
z_k \le 1-s_1 t_k
\]

\[
z_k \le 1-s_1T_1-s_2(t_k-T_1)
\]

\[
0 \le z_k \le 1
\]

\[
\max \sum_{k\in K} r_k j_k z_k
\]

Because all objective coefficients are nonnegative and the two upper-envelope
constraints define a concave decreasing impedance curve, \(z_k\) is tight at
the best feasible route travel time.

## Hidden Solver Implementation

The exact OD-edge flow model is conceptually clean but too large for a
size-limited local SCIP license on this instance. The hidden reference solver
therefore uses a compact path-based MILP:

- enumerate simple paths with travel time below \(T_2\),
- convert each path into one or more project-requirement alternatives,
- remove dominated alternatives,
- retain the best non-dominated candidate path options per OD,
- solve a project-selection and path-option MILP with SCIP,
- evaluate the resulting project set with the exact shortest-path evaluator.

The evaluator, not the compact candidate-path objective, is the authoritative
score for submissions.

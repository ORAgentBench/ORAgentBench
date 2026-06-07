# Reference Mathematical Model

This file is intended for benchmark designers. Hide it for blind agent runs.

## Sets

- \(T\): quarters.
- \(G\): finished assembly products.
- \(K\): production cells.
- \(M\): material kits.
- \(S\): subcontract suppliers.
- \(C\): customer segments.
- \(A^{KG}\): feasible cell-product production campaigns.
- \(A^{SG}\): supplier-product subcontracting terms.

## Variables

- \(R_{tkg}\ge0\): regular-time in-house production.
- \(O_{tkg}\ge0\): overtime in-house production.
- \(Y_{tkg}\in\{0,1\}\): production campaign setup.
- \(A_{tm}\ge0\): material procured.
- \(U_{ts}\in\{0,1\}\): supplier activated.
- \(Q_{tsg}\ge0\): subcontracted finished units.
- \(X_{tcg}\ge0\): shipped units.
- \(B_{tcg}\ge0\): end-of-quarter backlog.
- \(I_{tg}\ge0\): end-of-quarter inventory.

## Core Constraints

Regular and overtime cell-hour capacities:

\[
\sum_{g:(k,g)\in A^{KG}}\frac{h_g}{\eta_{kg}}R_{tkg}
\le H^R_k\alpha^R_{tk}
\quad \forall t,k
\]

\[
\sum_{g:(k,g)\in A^{KG}}\frac{h_g}{\eta_{kg}}O_{tkg}
\le H^O_k\alpha^O_{tk}
\quad \forall t,k.
\]

Campaign setup and production caps:

\[
R_{tkg}+O_{tkg}\le \bar q_{tkg}Y_{tkg}
\quad \forall t,(k,g)\in A^{KG}
\]

\[
R_{tkg}+O_{tkg}\ge \underline q_{kg}Y_{tkg}
\quad \forall t,(k,g)\in A^{KG}.
\]

If quarter \(t\) precedes the cell-product qualification quarter, then
\(Y_{tkg}=0\). Quarter-product override rows replace the normal cap
\(\bar q_{kg}\alpha^R_{tk}\); this includes the seed rule that `PROD_I` has
zero production cap in `2026Q2` on every cell.

Material balance:

\[
A_{tm}=\sum_{(k,g)\in A^{KG}}b_{gm}(R_{tkg}+O_{tkg})
\quad \forall t,m
\]

\[
A_{tm}\le \bar A_{tm}
\quad \forall t,m.
\]

Supplier activation:

\[
\sum_{g:(s,g)\in A^{SG}}Q_{tsg}\le \bar Q_{ts}U_{ts}
\quad \forall t,s
\]

\[
\sum_{g:(s,g)\in A^{SG}}Q_{tsg}\ge \underline Q_{ts}U_{ts}
\quad \forall t,s.
\]

Supplier-product terms:

\[
Q_{tsg}\le \bar q_{sg}U_{ts}
\quad \forall t,(s,g)\in A^{SG}.
\]

Rows not allowed or not yet qualified are forced to zero.

Product-level subcontract share:

\[
\sum_{t,s}Q_{tsg}\le \rho_g\sum_{t,c}X_{tcg}
\quad \forall g.
\]

Inventory balance:

\[
I_{tg}=I_{t-1,g}
+\sum_k(R_{tkg}+O_{tkg})
+\sum_sQ_{tsg}
-\sum_cX_{tcg}
\quad \forall t,g.
\]

Warehouse capacity:

\[
\sum_g \omega_g I_{tg}\le \Omega_t
\quad \forall t.
\]

Terminal inventory:

\[
I_{Tg}\ge \underline I_g
\quad \forall g.
\]

Backlog balance:

\[
B_{tcg}=B_{t-1,c,g}+D_{tcg}-X_{tcg}
\quad \forall t,c,g.
\]

Initial backlog is zero. Terminal backlog is zero.

Service rules:

\[
B_{tcg}\le \mu_{cg}D_{tcg}
\quad \forall t,c,g
\]

\[
\sum_tX_{tcg}\ge \phi_{cg}\sum_tD_{tcg}
\quad \forall c,g.
\]

Special fulfillment windows:

\[
X_{tcg}\ge \theta_{tcg}D_{tcg}
\quad \forall (t,c,g)\in\mathcal{F}.
\]

## Objective

Minimize conversion, overtime premium, material procurement, fixed cell
operation, campaign setup, subcontracting, supplier activation, inventory
holding, and delivery-delay costs.

The reference solver is implemented in `scripts/solve_reference.py` with
`PySCIPOpt` and `SCIP relative gap = 0.0005`.


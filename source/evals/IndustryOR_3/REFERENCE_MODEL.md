# Reference Mathematical Model

This file is intended for benchmark designers. Hide it for blind agent runs.

## Sets

- \(T\): months.
- \(G\): foldable-table products.
- \(P\): plants.
- \(S\): outsourcing suppliers.
- \(C\): sales channels.
- \(A^{PG}\): feasible plant-product campaigns.
- \(A^{SG}\): supplier-product terms.

## Variables

- \(W_{tp}\in\mathbb{Z}_+\): end-of-month workforce.
- \(H_{tp}\in\mathbb{Z}_+\): workers hired.
- \(F_{tp}\in\mathbb{Z}_+\): workers fired.
- \(R_{tpg}\ge0\): regular-time in-house production.
- \(O_{tpg}\ge0\): overtime in-house production.
- \(Y_{tpg}\in\{0,1\}\): plant-product setup active.
- \(U_{ts}\in\{0,1\}\): outsourcing supplier active.
- \(Q_{tsg}\ge0\): outsourced finished units.
- \(X_{tcg}\ge0\): sales fulfilled.
- \(B_{tcg}\ge0\): end-of-month backorders.
- \(I_{tg}\ge0\): end-of-month finished-goods inventory.

## Core Constraints

Workforce balance:

\[
W_{tp}=W_{t-1,p}+H_{tp}-F_{tp}
\quad \forall t,p.
\]

January uses the public initial workforce. Workforce, hiring, and firing respect
public lower bounds, upper bounds, and monthly action caps.

Regular and overtime labor capacities:

\[
\sum_{g:(p,g)\in A^{PG}}
\frac{a_g}{\pi_{pg}}R_{tpg}
\le
160\,e^R_p\,\alpha^R_{tp}\,W_{tp}
\quad \forall t,p
\]

\[
\sum_{g:(p,g)\in A^{PG}}
\frac{a_g}{\pi_{pg}}O_{tpg}
\le
20\,e^O_p\,\alpha^O_{tp}\,W_{tp}
\quad \forall t,p.
\]

Plant-product setup, qualification, and batch rules:

\[
R_{tpg}+O_{tpg}\le \bar q_{pg}\alpha^R_{tp}Y_{tpg}
\quad \forall (p,g)\in A^{PG},t
\]

\[
R_{tpg}+O_{tpg}\ge \underline q_{pg}Y_{tpg}
\quad \forall (p,g)\in A^{PG},t.
\]

If month \(t\) precedes the qualification month for \((p,g)\), then
\(Y_{tpg}=0\), which forces production to zero.

Supplier activation and product terms:

\[
\sum_{g:(s,g)\in A^{SG}}Q_{tsg}\le \bar Q_{ts}U_{ts}
\quad \forall t,s
\]

\[
\sum_{g:(s,g)\in A^{SG}}Q_{tsg}\ge \underline Q_{ts}U_{ts}
\quad \forall t,s
\]

\[
Q_{tsg}\le \bar q_{sg}U_{ts}
\quad \forall (s,g)\in A^{SG},t.
\]

Supplier-product rows with `allowed = 0` or not yet qualified are forced to
zero.

Outsourcing share cap:

\[
\sum_{t,s}Q_{tsg}\le \rho_g\sum_{t,c}X_{tcg}
\quad \forall g.
\]

Finished-goods inventory balance:

\[
I_{tg}=I_{t-1,g}
+\sum_{p:(p,g)\in A^{PG}}(R_{tpg}+O_{tpg})
+\sum_{s:(s,g)\in A^{SG}}Q_{tsg}
-\sum_cX_{tcg}
\quad \forall t,g.
\]

Warehouse space:

\[
\sum_g \omega_g I_{tg}\le \Omega_t
\quad \forall t.
\]

Terminal stock:

\[
I_{Tg}\ge \underline I_g
\quad \forall g.
\]

Backorder balance:

\[
B_{tcg}=B_{t-1,c,g}+D_{tcg}-X_{tcg}
\quad \forall t,c,g.
\]

Initial backorders are zero. Terminal backorders are zero.

Monthly and horizon service rules:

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

Maximize total net profit:

\[
\text{revenue}
- \text{regular wages}
- \text{overtime wages}
- \text{raw material}
- \text{hiring}
- \text{firing}
- \text{plant overhead}
- \text{setup}
- \text{outsourcing}
- \text{supplier fixed}
- \text{holding}
- \text{backorder}.
\]

The reference solver is implemented in `scripts/solve_reference.py` with
`PySCIPOpt` and `SCIP relative gap = 0.0005`.


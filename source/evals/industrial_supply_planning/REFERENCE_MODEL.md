# Reference Mathematical Model

This file is intended for benchmark designers. Hide it for blind agent runs.

## Sets

- \(T\): months.
- \(P\): plants.
- \(G\): finished product grades.
- \(M\): raw materials.
- \(W\): distribution centers.
- \(C\): customers.
- \(A^{PW}\): feasible plant-to-DC lanes.
- \(A^{WC}\): feasible DC-to-customer lanes.

## Variables

- \(r_{ptg}\ge0\): regular-time production of product \(g\).
- \(q_{ptg}\ge0\): overtime production of product \(g\).
- \(a_{ptm}\ge0\): raw material \(m\) procured by plant \(p\).
- \(u_{pt}\in\{0,1\}\): 1 if plant \(p\) is open.
- \(v_{pt}\in\{0,1\}\): 1 if plant \(p\) starts up.
- \(y_{ptg}\in\{0,1\}\): 1 if plant \(p\) sets up product campaign \(g\).
- \(h_{pwt}\in\{0,1\}\): 1 if plant-to-DC lane \((p,w)\) is used.
- \(k_{wct}\in\{0,1\}\): 1 if DC-to-customer lane \((w,c)\) is used.
- \(x_{pwtg}\ge0\): plant-to-DC shipment.
- \(z_{wctg}\ge0\): DC-to-customer shipment.
- \(I_{wtg}\ge0\): end-of-month DC inventory.
- \(s_{ctg}\ge0\): shortage.

## Core Constraints

Plant regular and overtime resource capacity:

\[
\sum_g \gamma^R_{pg} r_{ptg} \le \alpha^R_{pt}K^R_p u_{pt}
\quad \forall p,t
\]

\[
\sum_g \gamma^O_{pg} q_{ptg} \le \alpha^O_{pt}K^O_p u_{pt}
\quad \forall p,t.
\]

Minimum run if open:

\[
\sum_g(r_{ptg}+q_{ptg}) \ge L_pu_{pt}
\quad \forall p,t.
\]

Startup and minimum uptime:

\[
v_{pt}\ge u_{pt}-u_{p,t-1},\quad
v_{pt}\le u_{pt},\quad
v_{pt}\le 1-u_{p,t-1}.
\]

If plant \(p\) starts in month \(t\), it must remain open for its required
minimum uptime, clipped at the planning-horizon end.

Plant-product campaign setup, qualification, and batch rules:

\[
y_{ptg}\le u_{pt}
\quad \forall p,t,g
\]

\[
r_{ptg}+q_{ptg}\le \bar Y_{pg}y_{ptg},\quad
r_{ptg}+q_{ptg}\ge \underline Y_{pg}y_{ptg}
\quad \forall p,t,g.
\]

If month \(t\) is before the plant-product qualification month \(Q_{pg}\), then:

\[
r_{ptg}+q_{ptg}=0.
\]

Plant product balance:

\[
r_{ptg}+q_{ptg}=\sum_{w:(p,w)\in A^{PW}}x_{pwtg}
\quad \forall p,t,g.
\]

Raw-material bill-of-materials balance:

\[
a_{ptm}=\sum_g b_{gm}(r_{ptg}+q_{ptg})
\quad \forall p,t,m.
\]

Raw-material supply:

\[
a_{ptm}\le \bar A_{ptm}\quad \forall p,t,m.
\]

Raw-material take-or-pay minimums for listed contract rows:

\[
a_{ptm}\ge \underline A_{ptm}u_{pt}
\quad \forall (p,t,m)\in \mathcal{K}^{M}.
\]

Lane activation:

\[
\sum_g x_{pwtg}\le U_{pw}h_{pwt},\quad
\sum_g x_{pwtg}\ge \ell_{pw}h_{pwt}
\quad \forall (p,w),t.
\]

\[
\sum_g z_{wctg}\le V_{wc}k_{wct},\quad
\sum_g z_{wctg}\ge m_{wc}k_{wct}
\quad \forall (w,c),t.
\]

Route-product exclusions for listed exception rows:

\[
x_{pwtg}=0\quad \forall (p,w,g)\in \mathcal{E}^{PW}, t
\]

\[
z_{wctg}=0\quad \forall (w,c,g)\in \mathcal{E}^{WC}, t.
\]

DC inventory balance:

\[
I_{wtg}=I_{w,t-1,g}
+\sum_{p:(p,w)\in A^{PW}}x_{pwtg}
-\sum_{c:(w,c)\in A^{WC}}z_{wctg}
\quad \forall w,t,g.
\]

DC storage, throughput, and safety stock:

\[
\sum_g I_{wtg}\le H_w,\quad I_{wtg}\ge SS_{wtg}.
\]

For listed shelf-life or special storage caps:

\[
I_{wtg}\le \bar I_{wtg}\quad \forall (w,t,g)\in \mathcal{K}^{I}.
\]

\[
\sum_{p,g}x_{pwtg}\le R_w,\quad
\sum_{c,g}z_{wctg}\le Q_w.
\]

Demand and service:

\[
\sum_{w:(w,c)\in A^{WC}}z_{wctg}+s_{ctg}=D_{ctg}
\quad \forall c,t,g.
\]

\[
s_{ctg}\le \mu_{cg}D_{ctg},\quad
\sum_t s_{ctg}\le (1-\rho_{cg})\sum_tD_{ctg}.
\]

Customer-product sourcing-share rules for listed rows:

\[
\sum_{t,w\in W_{cg}^{*}}z_{wctg}
\ge \eta_{cg}\sum_{t,w:(w,c)\in A^{WC}}z_{wctg}.
\]

Month-specific split-delivery rules for listed rows:

\[
z_{wctg}\ge \theta_{wctg}D_{ctg}.
\]

Monthly CO2 budget includes raw materials, process emissions, and transport:

\[
\sum_{p,m}e^M_{ptm}a_{ptm}
+\sum_{p,g}e^P_{pg}(r_{ptg}+q_{ptg})
+\sum_{(p,w),g}e^{PW}_{pw}x_{pwtg}
+\sum_{(w,c),g}e^{WC}_{wc}z_{wctg}
\le B_t.
\]

## Objective

Minimize the sum of conversion, overtime premium, plant-product setup, raw
material purchase, plant fixed/startup, lane fixed activation, variable
transportation, inventory holding, and shortage costs.

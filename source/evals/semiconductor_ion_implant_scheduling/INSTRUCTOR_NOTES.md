# Instructor Notes

Primary source anchors:

- Chen, Fathi, Khakifirooz, and Wu, "Hybrid tabu search algorithm for unrelated parallel machine scheduling in semiconductor fabs with setup times, job release, and expired times," Computers & Industrial Engineering, 2022.
- El-Kholany, Ali, and Gebser, "Hybrid ASP-based multi-objective scheduling of semiconductor manufacturing processes," 2023.

Design intent:

- Preserve the industrial scheduling core: unrelated parallel implant tools, sequence-dependent setup, release/latest-start windows, and short-budget heuristic pressure.
- Add semiconductor-specific realism: reticle holds, furnace batch compatibility, maintenance windows, operator start capacity, implanter chamber clean resets, and FOUP buffer capacity between implant and anneal.
- Keep data synthetic but non-round, with moderate scale: 58 lots, 192 operations, 13 machines, 624 operation-machine latest-start rows, 18 maintenance windows, and multiple sparse rule tables.
- Public files disclose every enforced rule but avoid algebraic formulations and reference objectives.

Known reference behavior:

- The bundled oracle is a deterministic multi-start, batch-aware heuristic. It produces a strong feasible baseline and no useful dual bound.
- The family commitment rows are soft cost terms and are defined only for product families present in the lot table.
- FOUP buffer capacity and chamber clean rules are active in the reference solution, so they are not decorative constraints.
